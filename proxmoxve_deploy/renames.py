"""Resources that an earlier version registered under another Pulumi name.

Until 0.0.2 an alias or IP set of a guest was named without the guest, so only one guest could have
an `ipfilter-net0`. Pulumi finds a renamed resource if the program mentions the old name. But two
resources that mention the same one break the stack, and the inventory does not tell which of them
used to have it. The state does.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .models.firewall import Address, FirewallAlias, Ipset

_ADDRESSES: dict[str, type[Address]] = {
    "proxmoxve:firewall/aliasLegacy:AliasLegacy": FirewallAlias,
    "proxmoxve:firewall/ipsetLegacy:IpsetLegacy": Ipset,
}


def old_names(state: Iterable[dict[str, Any]]) -> dict[str, str]:
    """New name of every resource in the state that still has an old one."""
    result = {}
    for record in state:
        if model := _ADDRESSES.get(record["type"]):
            inputs = record.get("inputs") or {}
            now = model.model_construct(
                name=inputs.get("name"),
                vm_id=inputs.get("vmId"),
                container_id=inputs.get("containerId"),
            ).resource_name()
            before = record["urn"].rpartition("::")[2]
            if now != before:
                result[now] = before
    return result
