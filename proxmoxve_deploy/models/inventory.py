"""The whole inventory."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from typing import Annotated, Any

from pydantic import model_validator

from .access import Rbac
from .acme import Acme
from .base import Resource, Spec, removed
from .cluster import BackupJob, ClusterMisc, HaRule, Pool, Replication
from .container import Container
from .firewall import Firewall
from .guest import Guest
from .network import LinuxBridge, LinuxVlan, NodeDns, NodeHosts, NodeTime
from .provider import Provider
from .sdn import Sdn
from .storage import Download, Storages, Upload
from .vm import ClonedVm, Vm

NoHaGroups = Annotated[
    None, removed("в Proxmox VE 9 нет групп HA: опишите узлы в ha_rules с type: node-affinity")
]


class Inventory(Spec):
    provider: Provider
    vms: list[Vm] = []
    containers: list[Container] = []
    cloned_vms: list[ClonedVm] = []
    pools: list[Pool] = []
    ha_rules: list[HaRule] = []
    ha_groups: NoHaGroups = None
    backups: list[BackupJob] = []
    replications: list[Replication] = []
    rbac: Rbac | None = None
    firewall: Firewall | None = None
    acme: Acme | None = None
    cluster_misc: ClusterMisc | None = None
    storages: Storages | None = None
    downloads: list[Download] = []
    uploads: list[Upload] = []
    sdn: Sdn | None = None
    network_bridges: list[LinuxBridge] = []
    network_vlans: list[LinuxVlan] = []
    node_dns: list[NodeDns] = []
    node_hosts: list[NodeHosts] = []
    node_time: list[NodeTime] = []

    @model_validator(mode="before")
    @classmethod
    def _empty_section_is_absent(cls, data: Any) -> Any:
        """A section without items, typical for a template loop, reads as null in YAML."""
        if isinstance(data, dict):
            return {key: value for key, value in data.items() if value is not None}
        return data

    @model_validator(mode="after")
    def _tags_as_proxmox_stores_them(self) -> Inventory:
        """Sorted and, unless the cluster is told otherwise, in lower case. Any other form would
        look like a change on every run."""
        options = self.cluster_misc.options if self.cluster_misc else None
        style = options.tag_style if options else None
        keep_case = bool(style and style.case_sensitive)
        for guest in self.guests():
            if guest.tags:
                guest.tags = sorted({tag if keep_case else tag.lower() for tag in guest.tags})
        return self

    @model_validator(mode="after")
    def _no_duplicates(self) -> Inventory:
        names = Counter(resource.resource_name() for resource in self.resources())
        if repeated := [name for name, count in names.items() if count > 1]:
            raise ValueError(f"имя занято несколькими ресурсами: {', '.join(repeated)}")
        vmids = Counter(guest.vmid for guest in self.guests() if guest.vmid)
        if repeated := [str(vmid) for vmid, count in vmids.items() if count > 1]:
            raise ValueError(f"vmid занят несколькими машинами: {', '.join(repeated)}")
        return self

    def guests(self) -> list[Guest | ClonedVm]:
        return [*self.vms, *self.containers, *self.cloned_vms]

    def resources(self) -> Iterator[Resource]:
        """Everything that has to be registered in Pulumi, in the order of the inventory."""
        yield from _resources_in(self)


def _resources_in(value: Any) -> Iterator[Resource]:
    if isinstance(value, Resource):
        yield value
        yield from value.companions()
    elif isinstance(value, Spec):
        for _name, item in value:
            yield from _resources_in(item)
    elif isinstance(value, list):
        for item in value:
            yield from _resources_in(item)
