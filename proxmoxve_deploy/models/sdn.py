"""Software-defined networks.

Proxmox keeps changes of SDN objects pending until they are applied. The applier does that when it
is created. Its name contains a digest of the SDN section, so any change makes a new one. The
finalizer is created before all other objects, therefore deleted after them, and applies the
deletions.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from typing import Annotated, ClassVar, Literal

from pydantic import Field, PrivateAttr, model_validator

from .base import NoLegacy, Resource, Spec, removed

NoComment = Annotated[None, removed("в Proxmox VE у этого объекта нет комментария: уберите строку")]
VnetComment = Annotated[
    None, removed("в Proxmox VE у vnet нет comment, для подписи есть поле alias")
]

FINALIZER = "sdn:finalizer"
OBJECTS = "sdn:objects"


class SdnObject(Resource):
    def provides(self) -> Iterable[str]:
        return [OBJECTS]

    def requires(self) -> Iterable[str | None]:
        return [FINALIZER]


class Zone(SdnObject):
    label: ClassVar[str] = "sdn-zone-{name}"

    name: str = Field(serialization_alias="resource_id")
    comment: NoComment = None
    nodes: list[str] | None = None
    mtu: int | None = None
    dns: str | None = None
    dns_zone: str | None = None
    reverse_dns: str | None = None
    ipam: str | None = None

    def provides(self) -> Iterable[str]:
        return [OBJECTS, f"zone:{self.name}"]


class SimpleZone(Zone):
    sdk_class: ClassVar[str] = "sdn.zone.Simple"

    type: Literal["simple"] = Field(exclude=True)
    dhcp: str | None = None


class BridgedZone(Zone):
    bridge: str

    def requires(self) -> Iterable[str | None]:
        return [FINALIZER, f"bridge:*/{self.bridge}"]


class VlanZone(BridgedZone):
    sdk_class: ClassVar[str] = "sdn.zone.Vlan"

    type: Literal["vlan"] = Field(exclude=True)


class QinqZone(BridgedZone):
    sdk_class: ClassVar[str] = "sdn.zone.Qinq"

    type: Literal["qinq"] = Field(exclude=True)
    service_vlan: int
    service_vlan_protocol: str | None = None


class VxlanZone(Zone):
    sdk_class: ClassVar[str] = "sdn.zone.Vxlan"

    type: Literal["vxlan"] = Field(exclude=True)
    peers: list[str]


class EvpnZone(Zone):
    sdk_class: ClassVar[str] = "sdn.zone.Evpn"

    type: Literal["evpn"] = Field(exclude=True)
    controller: str
    vrf_vxlan: int
    advertise_subnets: bool | None = None
    disable_arp_nd_suppression: bool | None = None
    exit_nodes: list[str] | None = None
    exit_nodes_local_routing: bool | None = None
    primary_exit_node: str | None = None
    rt_import: str | None = None


AnyZone = Annotated[
    SimpleZone | VlanZone | QinqZone | VxlanZone | EvpnZone, Field(discriminator="type")
]


class Vnet(SdnObject):
    sdk_class: ClassVar[str] = "sdn.Vnet"
    label: ClassVar[str] = "sdn-vnet-{name}"

    name: str = Field(serialization_alias="resource_id")
    zone: str
    alias: str | None = None
    comment: VnetComment = None
    tag: int | None = None
    vlan_aware: bool | None = None
    isolate_ports: bool | None = None

    def provides(self) -> Iterable[str]:
        return [OBJECTS, f"vnet:{self.name}", f"unapplied-vnet:{self.name}"]

    def requires(self) -> Iterable[str | None]:
        return [FINALIZER, f"zone:{self.zone}"]


class DhcpRange(Spec):
    start_address: str
    end_address: str


class Subnet(SdnObject):
    sdk_class: ClassVar[str] = "sdn.Subnet"
    label: ClassVar[str] = "sdn-subnet-{cidr}"

    cidr: str
    vnet: str
    gateway: str | None = None
    snat: bool | None = None
    dhcp_dns_server: str | None = None
    dhcp_range: DhcpRange | None = None
    dns_zone_prefix: str | None = None

    def resource_name(self) -> str:
        return super().resource_name().replace("/", "-")

    def requires(self) -> Iterable[str | None]:
        return [FINALIZER, f"unapplied-vnet:{self.vnet}"]


class OpenfabricFabric(SdnObject):
    sdk_class: ClassVar[str] = "sdn.fabric.Openfabric"
    formerly: ClassVar[str] = "proxmoxve:sdn/fabric/openfabricLegacy:OpenfabricLegacy"
    label: ClassVar[str] = "sdn-fabric-openfabric-{name}"

    name: str = Field(serialization_alias="resource_id")
    ip_prefix: str | None = None
    ip6_prefix: str | None = None
    csnp_interval: int | None = None
    hello_interval: int | None = None
    legacy: NoLegacy = None

    def provides(self) -> Iterable[str]:
        return [OBJECTS, f"fabric:{self.name}"]


class OspfFabric(SdnObject):
    sdk_class: ClassVar[str] = "sdn.fabric.Ospf"
    formerly: ClassVar[str] = "proxmoxve:sdn/fabric/ospfLegacy:OspfLegacy"
    label: ClassVar[str] = "sdn-fabric-ospf-{name}"

    name: str = Field(serialization_alias="resource_id")
    area: str
    ip_prefix: str
    legacy: NoLegacy = None

    def provides(self) -> Iterable[str]:
        return [OBJECTS, f"fabric:{self.name}"]


class FabricNode(SdnObject):
    fabric_id: str
    node_id: str
    interface_names: list[str]
    legacy: NoLegacy = None

    def requires(self) -> Iterable[str | None]:
        return [FINALIZER, f"fabric:{self.fabric_id}"]


class OpenfabricNode(FabricNode):
    sdk_class: ClassVar[str] = "sdn.fabric.node.Openfabric"
    formerly: ClassVar[str] = "proxmoxve:sdn/fabric/node/openfabricLegacy:OpenfabricLegacy"
    label: ClassVar[str] = "sdn-fabric-node-openfabric-{fabric_id}-{node_id}"

    ip: str | None = None
    ip6: str | None = None


class OspfNode(FabricNode):
    sdk_class: ClassVar[str] = "sdn.fabric.node.Ospf"
    formerly: ClassVar[str] = "proxmoxve:sdn/fabric/node/ospfLegacy:OspfLegacy"
    label: ClassVar[str] = "sdn-fabric-node-ospf-{fabric_id}-{node_id}"

    ip: str


class Applier(Resource):
    sdk_class: ClassVar[str] = "sdn.Applier"
    label: ClassVar[str] = "sdn-applier"

    on_create: bool | None = None
    on_destroy: bool | None = None
    legacy: NoLegacy = None

    _vnets: list[str] = PrivateAttr(default=[])
    _digest: str = PrivateAttr(default="")

    def resource_name(self) -> str:
        return f"{self.label}-{self._digest}"

    def provides(self) -> Iterable[str]:
        return [f"vnet:{name}" for name in self._vnets]

    def requires(self) -> Iterable[str | None]:
        return [OBJECTS]

    def companions(self) -> Iterable[Resource]:
        if self.on_destroy is not False:
            finalizer = Finalizer(on_create=False, on_destroy=True)
            finalizer._digest = self._digest
            yield finalizer


class Finalizer(Applier):
    label: ClassVar[str] = "sdn-finalizer"

    def provides(self) -> Iterable[str]:
        return [FINALIZER]

    def requires(self) -> Iterable[str | None]:
        return []

    def companions(self) -> Iterable[Resource]:
        return []


class Sdn(Spec):
    zones: list[AnyZone] = []
    vnets: list[Vnet] = []
    subnets: list[Subnet] = []
    fabric_openfabric: list[OpenfabricFabric] = []
    fabric_ospf: list[OspfFabric] = []
    fabric_node_openfabric: list[OpenfabricNode] = []
    fabric_node_ospf: list[OspfNode] = []
    applier: Applier | None = None

    @model_validator(mode="after")
    def _describe_objects_to_applier(self) -> Sdn:
        if self.applier:
            objects = self.model_dump_json(exclude={"applier"}, exclude_none=True)
            self.applier._digest = hashlib.sha256(objects.encode()).hexdigest()[:8]
            self.applier._vnets = [vnet.name for vnet in self.vnets]
        return self
