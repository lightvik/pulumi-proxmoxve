"""Template functions that read the Proxmox VE API.

Every function is a GET request. Its arguments are the endpoint, the API token, the parameters of
the path in the order they appear there, and `insecure`.
"""

from __future__ import annotations

import json
import ssl
import string
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from inspect import Parameter, Signature
from types import SimpleNamespace
from typing import Any

from .errors import UserError

TIMEOUT = 30

_ZONE = "/cluster/sdn/zones/{id}"
_FABRIC = "/cluster/sdn/fabrics/fabric/{id}"
_FABRIC_NODE = "/cluster/sdn/fabrics/node/{fabric_id}/{node_id}"
_APT = "/nodes/{node_name}/apt/repositories"

# Names follow the data sources of pulumi-proxmoxve.
_PATHS = {
    "get_version": "/version",
    "get_nodes": "/nodes",
    "get_node": "/nodes/{node_name}/status",
    "get_vms": "/nodes/{node_name}/qemu",
    "get_vm": "/nodes/{node_name}/qemu/{vm_id}/config",
    "get_containers": "/nodes/{node_name}/lxc",
    "get_container": "/nodes/{node_name}/lxc/{vm_id}/config",
    "get_datastores": "/nodes/{node_name}/storage",
    "get_files": "/nodes/{node_name}/storage/{datastore_id}/content",
    "get_file": "/nodes/{node_name}/storage/{datastore_id}/content/{file_id}",
    "get_dns": "/nodes/{node_name}/dns",
    "get_hosts": "/nodes/{node_name}/hosts",
    "get_time": "/nodes/{node_name}/time",
    "get_haresources": "/cluster/ha/resources",
    "get_haresource": "/cluster/ha/resources/{resource_id}",
    "get_harules": "/cluster/ha/rules",
    "get_harule": "/cluster/ha/rules/{rule}",
    "get_pools": "/pools",
    "get_pool": "/pools/{pool_id}",
    "get_roles": "/access/roles",
    "get_role": "/access/roles/{role_id}",
    "get_groups": "/access/groups",
    "get_group": "/access/groups/{group_id}",
    "get_users": "/access/users",
    "get_user": "/access/users/{user_id}",
    "get_replications": "/cluster/replication",
    "get_replication": "/cluster/replication/{id}",
    "acme.get_accounts": "/cluster/acme/account",
    "acme.get_account": "/cluster/acme/account/{name}",
    "acme.get_plugins": "/cluster/acme/plugins",
    "acme.get_plugin": "/cluster/acme/plugins/{plugin}",
    "apt.get_repository": _APT,
    "apt.standard.get_repository": _APT,
    "backup.get_jobs": "/cluster/backup",
    "hardware.get_mappings": "/cluster/mapping",
    "hardware.mapping.get_dir": "/cluster/mapping/dir/{name}",
    "hardware.mapping.get_pci": "/cluster/mapping/pci/{name}",
    "hardware.mapping.get_usb": "/cluster/mapping/usb/{name}",
    "metrics.get_server": "/cluster/metrics/server/{name}",
    "sdn.get_zones": "/cluster/sdn/zones",
    "sdn.get_zone": _ZONE,
    "sdn.zone.get_simple": _ZONE,
    "sdn.zone.get_vlan": _ZONE,
    "sdn.zone.get_qinq": _ZONE,
    "sdn.zone.get_vxlan": _ZONE,
    "sdn.zone.get_evpn": _ZONE,
    "sdn.get_vnets": "/cluster/sdn/vnets",
    "sdn.get_vnet": "/cluster/sdn/vnets/{id}",
    "sdn.fabric.get_openfabric": _FABRIC,
    "sdn.fabric.get_ospf": _FABRIC,
    "sdn.fabric.node.get_openfabric": _FABRIC_NODE,
    "sdn.fabric.node.get_ospf": _FABRIC_NODE,
}


def proxmox_get(
    endpoint: str, api_token: str, path: str, insecure: bool = False, **params: Any
) -> Any:
    """GET request to any path of the API, for example `/nodes`."""
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    url = f"{endpoint.rstrip('/')}/api2/json{path}" + (f"?{query}" if query else "")
    if not url.startswith("https://"):
        raise UserError(f"Proxmox API: адрес должен начинаться с https://, а указан {endpoint}")
    request = urllib.request.Request(url, headers={"Authorization": f"PVEAPIToken={api_token}"})
    context = ssl.create_default_context()
    if insecure:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(request, context=context, timeout=TIMEOUT) as response:
            return json.load(response)["data"]
    except urllib.error.HTTPError as error:
        raise UserError(f"Proxmox API: {path}: {error.code} {error.reason}") from None
    except OSError as error:
        reason = getattr(error, "reason", error)
        raise UserError(f"Proxmox API: {endpoint} не отвечает: {reason}") from None


def _get_subnet(endpoint: str, api_token: str, vnet: str, cidr: str, insecure: bool = False) -> Any:
    """Proxmox calls a subnet `<zone>-<address>-<mask>`, so find it by the address instead."""
    path = f"/cluster/sdn/vnets/{urllib.parse.quote(vnet, safe='')}/subnets"
    for subnet in proxmox_get(endpoint, api_token, path, insecure):
        if subnet["cidr"] == cidr:
            return subnet
    raise UserError(f"Proxmox API: в vnet {vnet} нет подсети {cidr}")


def _function(name: str, path: str) -> Callable[..., Any]:
    placeholders = [field for _, field, _, _ in string.Formatter().parse(path) if field]
    kind = Parameter.POSITIONAL_OR_KEYWORD
    signature = Signature(
        [Parameter(item, kind) for item in ("endpoint", "api_token", *placeholders)]
        + [Parameter("insecure", kind, default=False)]
    )

    def call(*args: Any, **kwargs: Any) -> Any:
        try:
            given = signature.bind(*args, **kwargs)
        except TypeError as error:
            raise UserError(f"{name}{signature}: {error}") from None
        given.apply_defaults()
        values = given.arguments
        quoted = {key: urllib.parse.quote(str(values[key]), safe="") for key in placeholders}
        return proxmox_get(
            values["endpoint"], values["api_token"], path.format_map(quoted), values["insecure"]
        )

    return call


def _build() -> dict[str, Any]:
    functions: dict[str, Any] = {"proxmox_get": proxmox_get}
    for name, path in _PATHS.items():
        *namespaces, last = name.split(".")
        function = _function(name, path)
        if not namespaces:
            # The data sources come in two flavours, templates may use either name.
            functions[last] = functions[f"{last}_legacy"] = function
            continue
        target = functions.setdefault(namespaces[0], SimpleNamespace())
        for namespace in namespaces[1:]:
            if not hasattr(target, namespace):
                setattr(target, namespace, SimpleNamespace())
            target = getattr(target, namespace)
        setattr(target, last, function)
    functions["get_vm2_legacy"] = functions["get_vm"]
    functions["sdn"].get_subnet = _get_subnet
    return functions


TEMPLATE_FUNCTIONS = _build()
