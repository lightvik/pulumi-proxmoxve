"""What virtual machines and containers have in common."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated, Any, ClassVar

from pydantic import Field, SecretStr, model_validator

from .base import Keep, Resource, Spec, removed

NoHaGroup = Annotated[
    None, removed("в Proxmox VE 9 нет групп HA: опишите узлы в ha_rules с type: node-affinity")
]


class Startup(Spec):
    order: int | None = None
    up_delay: int | None = None
    down_delay: int | None = None


class Dns(Spec):
    servers: list[str] | None = None
    domain: str | None = None


class IpAddress(Spec):
    address: str
    gateway: str | None = None


class IpConfig(Spec):
    ipv4: IpAddress | None = None
    ipv6: IpAddress | None = None


class UserAccount(Spec):
    password: SecretStr | None = None
    keys: list[str] | None = None


class Ha(Spec):
    """The guest under control of the HA manager."""

    enabled: bool = True
    state: str = "started"
    max_restart: int | None = None
    max_relocate: int | None = None
    failback: bool | None = None
    auto_rebalance: bool | None = None
    comment: str | None = None
    group: NoHaGroup = None


class HaResource(Resource):
    sdk_class: ClassVar[str] = "Haresource"
    formerly: ClassVar[str] = "proxmoxve:index/haresourceLegacy:HaresourceLegacy"
    label: ClassVar[str] = "ha-resource-{guest_name}"

    guest_name: str = Field(exclude=True)
    vmid: int = Field(exclude=True)
    resource_id: str
    state: str
    max_restart: int | None = None
    max_relocate: int | None = None
    failback: bool | None = None
    auto_rebalance: bool | None = None
    comment: str | None = None

    def provides(self) -> Iterable[str]:
        return [f"ha:{self.resource_id}"]

    def requires(self) -> Iterable[str]:
        return [f"guest:{self.vmid}"]


class Guest(Resource):
    """A virtual machine or a container. Its Pulumi name is the bare name."""

    label: ClassVar[str] = "{name}"
    ha_prefix: ClassVar[str]

    name: str
    vmid: int = Field(serialization_alias="vm_id")
    node: str = Field(serialization_alias="node_name")
    description: str | None = None
    tags: list[str] | None = None
    pool_id: str | None = None
    protection: bool | None = None
    protect: bool = Field(default=False, exclude=True)
    ha: Ha | None = Field(default=None, exclude=True)
    started: bool | Keep | None = None

    @model_validator(mode="after")
    def _ha_decides_whether_it_runs(self) -> Guest:
        """Otherwise the guest would be started here and stopped by the HA manager every time."""
        if self.started is None and self.ha and self.ha.enabled:
            self.started = False if self.ha.state in ("stopped", "disabled") else None
        return self

    def sdk_args(self) -> dict[str, Any]:
        args = super().sdk_args()
        args["description"] = self.description or ""
        args["tags"] = self.tags or ["pulumi"]
        return args

    def provides(self) -> Iterable[str]:
        return [f"guest:{self.vmid}"]

    def requires(self) -> Iterable[str | None]:
        yield f"pool:{self.pool_id}"
        for bridge in self.bridges():
            yield f"bridge:{self.node}/{bridge}"
            yield f"vnet:{bridge}"
        for datastore in self.datastores():
            yield f"storage:{datastore}"

    def bridges(self) -> Iterable[str]:
        return ()

    def datastores(self) -> Iterable[str | None]:
        return ()

    def companions(self) -> Iterable[Resource]:
        if self.ha and self.ha.enabled:
            settings = self.ha.model_dump(exclude={"enabled"}, exclude_none=True)
            yield HaResource(
                guest_name=self.name,
                vmid=self.vmid,
                resource_id=f"{self.ha_prefix}:{self.vmid}",
                **settings,
            )
