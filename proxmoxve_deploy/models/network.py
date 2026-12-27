"""Network and system settings of the nodes."""

from __future__ import annotations

from collections.abc import Iterable
from typing import ClassVar

from pydantic import Field

from .base import Node, Resource, Spec


class LinuxInterface(Resource):
    node: Node
    name: str
    address: str | None = None
    address6: str | None = None
    autostart: bool | None = None
    comment: str | None = None
    gateway: str | None = None
    gateway6: str | None = None
    mtu: int | None = None
    reload: bool | None = None
    timeout_reload: int | None = None

    def provides(self) -> Iterable[str]:
        return [f"bridge:{self.node}/{self.name}", f"bridge:*/{self.name}"]


class LinuxBridge(LinuxInterface):
    sdk_class: ClassVar[str] = "network.linux.Bridge"
    label: ClassVar[str] = "bridge-{node}-{name}"

    ports: list[str] | None = None
    vids: str | None = None
    vlan_aware: bool | None = None

    def requires(self) -> Iterable[str]:
        return [f"bridge:{self.node}/{port}" for port in self.ports or []]


class LinuxVlan(LinuxInterface):
    sdk_class: ClassVar[str] = "network.linux.Vlan"
    label: ClassVar[str] = "vlan-{node}-{name}"

    interface: str | None = None
    vlan: int | None = None

    def requires(self) -> Iterable[str]:
        # The name is either `<device>.<tag>` or anything, with the device given explicitly.
        device = self.interface or self.name.rpartition(".")[0]
        return [f"bridge:{self.node}/{device}"]


class NodeDns(Resource):
    sdk_class: ClassVar[str] = "DnsLegacy"
    label: ClassVar[str] = "dns-{node}"

    node: Node
    domain: str
    servers: list[str]


class HostsEntry(Spec):
    address: str
    hostnames: list[str]


class NodeHosts(Resource):
    sdk_class: ClassVar[str] = "HostsLegacy"
    label: ClassVar[str] = "hosts-{node}"

    node: Node
    entries: list[HostsEntry] = Field(serialization_alias="entry")


class NodeTime(Resource):
    sdk_class: ClassVar[str] = "TimeLegacy"
    label: ClassVar[str] = "time-{node}"

    node: Node
    time_zone: str
