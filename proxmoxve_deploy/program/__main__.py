"""The Pulumi program: registers everything the inventory describes."""

from __future__ import annotations

import json
import os
from operator import attrgetter
from pathlib import Path
from typing import Any

import pulumi
import pulumi_proxmoxve
from pydantic import SecretStr

from proxmoxve_deploy.graph import plan
from proxmoxve_deploy.loader import load_inventory
from proxmoxve_deploy.models.provider import Provider


def hide_secrets(value: Any) -> Any:
    """Turn every SecretStr into a Pulumi secret: masked in the output, encrypted in the state."""
    if isinstance(value, SecretStr):
        return pulumi.Output.secret(value.get_secret_value())
    if isinstance(value, dict):
        return {key: hide_secrets(item) for key, item in value.items()}
    if isinstance(value, list):
        return [hide_secrets(item) for item in value]
    return value


def connect(settings: Provider) -> pulumi_proxmoxve.Provider:
    args = hide_secrets(settings.sdk_args())
    if "ssh" in args:
        # Provider settings travel as JSON, where only the Args class gives the right field names.
        args["ssh"] = pulumi_proxmoxve.ProviderSshArgs(**args["ssh"])
    return pulumi_proxmoxve.Provider("proxmox", **args)


def main() -> None:
    inventory = load_inventory(Path(os.environ["INVENTORY"]))
    provider = connect(inventory.provider)
    old_names = json.loads(os.environ.get("OLD_NAMES", "{}"))
    registered: dict[str, pulumi.Resource] = {}

    for resource, dependencies in plan(inventory):
        name = resource.resource_name()
        options = pulumi.ResourceOptions(
            provider=provider,
            depends_on=[registered[item.resource_name()] for item in dependencies],
            ignore_changes=resource.ignore_changes(),
            # Names and IDs in Proxmox are unique: a replacement cannot exist next to the original.
            delete_before_replace=True,
            protect=getattr(resource, "protect", False),
            aliases=[pulumi.Alias(name=old_names[name])] if name in old_names else None,
        )
        sdk_class = attrgetter(resource.sdk_class)(pulumi_proxmoxve)
        registered[name] = sdk_class(name, **hide_secrets(resource.sdk_args()), opts=options)


main()
