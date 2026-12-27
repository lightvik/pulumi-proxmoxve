"""The models against pulumi-proxmoxve: a new provider version must not go unnoticed."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import NoneType, UnionType
from typing import Annotated, Any, Literal, Union, get_args, get_origin

import pytest
import sdk
from pydantic import SecretStr

from proxmoxve_deploy.models import Inventory, Resource, Spec
from proxmoxve_deploy.models.guest import HaResource
from proxmoxve_deploy.models.provider import Provider
from proxmoxve_deploy.models.sdn import Finalizer

# Resources that the inventory does not describe. A new provider version may bring more.
NOT_OFFERED_RESOURCES = {
    # Do not exist since Proxmox VE 9, replaced by HA rules.
    "Hagroup",
    # Another implementation of what `vms` already does.
    "Vm2",
    # Nobody has needed them so far.
    "apt.standard.Repository",
    "ceph.Fs",
    "ceph.Mds",
    "ceph.Pool",
    "cloudinit.Bootstrap",
    "custom.cpu.Model",
    "network.Applier",
    "network.linux.Bond",
    "network.ovs.Bond",
    "network.ovs.Bridge",
    "network.ovs.Intport",
    "node.Config",
    "node.disk.Zfs",
    "sdn.controller.Bgp",
    "sdn.controller.Evpn",
    "storage.Cephfs",
    "storage.Rbd",
}

# SDK arguments that the inventory leaves out on purpose.
NOT_OFFERED = {
    # Set for every network device, and in the wrong place here.
    "VmLegacy": {"mac_addresses"},
    "ContainerLegacy": {
        # Replaced by the `servers` list.
        "initialization.dns.server",
        # Computed by the provider.
        "disk.path_in_datastore",
        "mount_points.path_in_datastore",
    },
    # Security groups exist only in the cluster as a whole. The position is computed.
    "cluster.firewall.security.GroupLegacy": {"container_id", "node_name", "vm_id", "rules.pos"},
    "firewall.RulesLegacy": {"rules.pos"},
    # A clone keeps the hardware of its source; anything else is a job for `vms`.
    "cloned.Vm": {"cdrom", "cpu", "delete", "disk", "memory", "network", "rng", "timeouts", "vga"},
    # Computed by the provider.
    "FileLegacy": {"source_file.changed"},
    # Groups do not exist since Proxmox VE 9, the type is part of the ID.
    "Haresource": {"group", "type"},
    # Write-only twins of the secrets: they would need a version number changed by hand.
    "acme.dns.Plugin": {"data_wo", "data_wo_version"},
    "metrics.Server": {"influx_token_wo", "influx_token_wo_version"},
    "realm.Openid": {"client_key_wo", "client_key_wo_version"},
    # The inventory states every VM ID; tickets live for two hours.
    "Provider": {
        "auth_ticket",
        "csrf_prevention_token",
        "random_vm_id_end",
        "random_vm_id_start",
        "random_vm_ids",
    },
}

# The model has a default or derives the value, so the inventory may leave them out.
DEFAULTED = {
    "download.File": {"content_type"},
    "Replication": {"type"},
    "VmLegacy": {"disks.interface"},
    "ContainerLegacy": {"network_interfaces.name"},
}

# Converted before they reach the SDK: (our type, SDK type).
CONVERTED = {
    ("VmLegacy", "network_devices.trunks"): ("list[int]", "str"),
    ("cloned.Vm", "resource_id"): ("int", "str"),
}


def _members(annotation: Any) -> list[Any]:
    """Types behind Optional, Annotated, and `| Literal["keep"]`."""
    if get_origin(annotation) is Annotated:
        return _members(get_args(annotation)[0])
    if get_origin(annotation) in (Union, UnionType):
        return [member for item in get_args(annotation) for member in _members(item)]
    if annotation is NoneType or get_origin(annotation) is Literal:
        return []
    return [annotation]


def _specs(annotation: Any) -> Iterator[type[Spec]]:
    for member in _members(annotation):
        if isinstance(member, type) and issubclass(member, Spec):
            yield member
        for item in get_args(member):
            yield from _specs(item)


def _resource_classes(spec: type[Spec]) -> Iterator[type[Resource]]:
    if issubclass(spec, Resource):
        yield spec
        return
    for field in spec.model_fields.values():
        for nested in _specs(field.annotation):
            yield from _resource_classes(nested)


RESOURCES = sorted({*_resource_classes(Inventory), HaResource, Finalizer}, key=lambda c: c.__name__)


def _kind(annotation: Any) -> str:
    [member] = _members(annotation)
    if get_origin(member) is list:
        return f"list[{_kind(get_args(member)[0])}]"
    if get_origin(member) is dict:
        key, value = get_args(member)
        return f"dict[{_kind(key)}, {_kind(value)}]"
    if member is SecretStr:
        return "str"
    return "Args" if issubclass(member, Spec) else member.__name__


def _compare(
    model: type[Spec], directory: Path, args_class: str, where: str = ""
) -> Iterator[tuple[str, str]]:
    """Every difference as (kind of problem, field)."""
    offered = sdk.arguments(directory, args_class)
    known = set()
    for name, field in model.model_fields.items():
        if field.exclude:
            continue
        argument = field.serialization_alias or name
        path = f"{where}{argument}"
        known.add(argument)
        if argument not in offered:
            yield "unknown to the SDK", path
            continue
        ours, theirs = _kind(field.annotation), offered[argument].kind
        nested_class = theirs.removeprefix("list[").removeprefix("dict[str, ").rstrip("]")
        if nested_class.endswith("Args"):
            theirs = theirs.replace(nested_class, "Args")
        if ours != theirs:
            yield f"{ours} instead of {theirs}", path
        if offered[argument].required and not field.is_required():
            yield "required by the SDK", path
        if nested_class.endswith("Args"):
            for nested in _specs(field.annotation):
                yield from _compare(nested, directory, nested_class, f"{path}.")
    for argument in offered.keys() - known:
        yield "not offered", f"{where}{argument}"


def _allowed(sdk_class: str) -> set[tuple[str, str]]:
    return (
        {("not offered", path) for path in NOT_OFFERED.get(sdk_class, ())}
        | {("required by the SDK", path) for path in DEFAULTED.get(sdk_class, ())}
        | {
            (f"{ours} instead of {theirs}", path)
            for (name, path), (ours, theirs) in CONVERTED.items()
            if name == sdk_class
        }
    )


@pytest.mark.parametrize("model", RESOURCES, ids=lambda model: model.__name__)
def test_resource_matches_sdk(model: type[Resource]) -> None:
    directory, name = sdk.find(model.sdk_class)
    differences = set(_compare(model, directory, f"{name}Args"))
    derived = {("required by the SDK", model.id_field)} if model.id_field else set()
    assert differences == _allowed(model.sdk_class) | derived


def test_every_resource_of_the_sdk_is_considered() -> None:
    def base(name: str) -> str:
        return name.removesuffix("Legacy")

    used = {base(model.sdk_class) for model in RESOURCES}
    assert {base(name) for name in sdk.resources()} - used == NOT_OFFERED_RESOURCES


def test_provider_matches_sdk() -> None:
    assert set(_compare(Provider, sdk.ROOT, "ProviderArgs")) == _allowed("Provider")
