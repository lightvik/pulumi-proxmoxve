"""Firewall of the cluster, the nodes and the guests."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Annotated, ClassVar

from pydantic import Field

from .base import Node, Resource, Spec, removed

ALLOW_RULES = "firewall:rules"
"""Everything the cluster firewall needs before it is switched on, or it may cut off access."""

ClusterOnly = Annotated[
    None, removed("группы безопасности общие для кластера: уберите привязку к узлу или машине")
]


class LogRatelimit(Spec):
    enabled: bool | None = None
    burst: int | None = None
    rate: str | None = None


class ClusterFirewall(Resource):
    sdk_class: ClassVar[str] = "cluster.FirewallLegacy"
    label: ClassVar[str] = "cluster-firewall"

    enabled: bool | None = None
    ebtables: bool | None = None
    forward_policy: str | None = None
    input_policy: str | None = None
    output_policy: str | None = None
    log_ratelimit: LogRatelimit | None = None

    def requires(self) -> Iterable[str]:
        return [ALLOW_RULES]


class NodeFirewall(Resource):
    sdk_class: ClassVar[str] = "node.Firewall"
    label: ClassVar[str] = "node-firewall-{node}"

    node: Node
    enabled: bool | None = None
    nftables: bool | None = None
    ndp: bool | None = None
    nosmurfs: bool | None = None
    tcpflags: bool | None = None
    log_level_in: str | None = None
    log_level_out: str | None = None
    log_level_forward: str | None = None
    smurf_log_level: str | None = None
    tcp_flags_log_level: str | None = None
    nf_conntrack_allow_invalid: bool | None = None
    nf_conntrack_max: int | None = None
    nf_conntrack_tcp_timeout_established: int | None = None

    def provides(self) -> Iterable[str]:
        return [ALLOW_RULES]


class Rule(Spec):
    type: str | None = None
    action: str | None = None
    enabled: bool | None = None
    comment: str | None = None
    source: str | None = None
    dest: str | None = None
    proto: str | None = None
    dport: str | None = None
    sport: str | None = None
    iface: str | None = None
    log: str | None = None
    macro: str | None = None
    security_group: str | None = None
    pos: int | None = None

    def uses(self) -> Iterable[str]:
        """The security group, aliases and IP sets the rule mentions."""
        if self.security_group:
            yield f"security-group:{self.security_group}"
        for entry in re.split(r"[,\s]+", f"{self.source or ''},{self.dest or ''}"):
            yield f"address:{entry.removeprefix('+').rpartition('/')[2]}"


class Scoped(Resource):
    """An object that belongs to the cluster, a node, a VM or a container."""

    node_name: str | None = None
    vm_id: int | None = None
    container_id: int | None = None

    def guest(self) -> int | None:
        return self.vm_id or self.container_id

    def provides(self) -> Iterable[str]:
        return [] if self.guest() else [ALLOW_RULES]

    def requires(self) -> Iterable[str]:
        return [f"guest:{self.guest()}"]


class FirewallAlias(Scoped):
    sdk_class: ClassVar[str] = "firewall.AliasLegacy"
    label: ClassVar[str] = "fw-alias-{name}"

    name: str
    cidr: str
    comment: str | None = None

    def provides(self) -> Iterable[str]:
        return [*super().provides(), f"address:{self.name}"]


class IpsetEntry(Spec):
    name: str
    comment: str | None = None
    nomatch: bool | None = None


class Ipset(Scoped):
    sdk_class: ClassVar[str] = "firewall.IpsetLegacy"
    label: ClassVar[str] = "fw-ipset-{name}"

    name: str
    comment: str | None = None
    cidrs: list[IpsetEntry] | None = None

    def provides(self) -> Iterable[str]:
        return [*super().provides(), f"address:{self.name}"]

    def requires(self) -> Iterable[str]:
        # An entry may be the name of an alias.
        entries = (entry.name.rpartition("/")[2] for entry in self.cidrs or [])
        return [*super().requires(), *(f"address:{name}" for name in entries if name != self.name)]


class FirewallOptions(Scoped):
    """Firewall settings of one VM or container."""

    sdk_class: ClassVar[str] = "firewall.OptionsLegacy"
    label: ClassVar[str] = "fw-options-{name}"

    name: str = Field(exclude=True)
    node_name: str
    enabled: bool | None = None
    dhcp: bool | None = None
    ipfilter: bool | None = None
    macfilter: bool | None = None
    ndp: bool | None = None
    radv: bool | None = None
    input_policy: str | None = None
    output_policy: str | None = None
    log_level_in: str | None = None
    log_level_out: str | None = None


class FirewallRules(Scoped):
    sdk_class: ClassVar[str] = "firewall.RulesLegacy"
    label: ClassVar[str] = "fw-rules-{name}"

    name: str = Field(exclude=True)
    rules: list[Rule] | None = None

    def requires(self) -> Iterable[str]:
        yield from super().requires()
        for rule in self.rules or []:
            yield from rule.uses()


class SecurityGroup(Resource):
    """A named set of rules that other rule lists include."""

    # The newer `Group` cannot read the state of this class: it keeps ports and addresses as lists.
    sdk_class: ClassVar[str] = "cluster.firewall.security.GroupLegacy"
    label: ClassVar[str] = "fw-security-group-{name}"

    name: str
    comment: str | None = None
    rules: list[Rule] | None = None
    node_name: ClusterOnly = None
    vm_id: ClusterOnly = None
    container_id: ClusterOnly = None

    def provides(self) -> Iterable[str]:
        return [ALLOW_RULES, f"security-group:{self.name}"]

    def requires(self) -> Iterable[str]:
        for rule in self.rules or []:
            yield from rule.uses()


class Firewall(Spec):
    cluster: ClusterFirewall | None = None
    security_groups: list[SecurityGroup] = []
    node_firewalls: list[NodeFirewall] = []
    aliases: list[FirewallAlias] = []
    ipsets: list[Ipset] = []
    options: list[FirewallOptions] = []
    rules: list[FirewallRules] = []
