"""LXC containers."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated, ClassVar

from pydantic import Field, model_validator

from .base import Keep, Spec, file_keys, removed
from .guest import Dns, Guest, IpConfig, Startup, UserAccount

NoUsername = Annotated[None, removed("в контейнере настраивается только root: уберите username")]


class ContainerCpu(Spec):
    cores: int = 1
    architecture: str | None = None
    limit: float | None = None
    units: int | None = None


class ContainerMemory(Spec):
    dedicated: int = 512
    swap: int | None = None


class ContainerDisk(Spec):
    size: int = 4
    datastore: str = Field(default="local", serialization_alias="datastore_id")
    path_in_datastore: str | None = None
    acl: bool | None = None
    quota: bool | None = None
    replicate: bool | None = None
    mount_options: list[str] | None = None


class ContainerNetwork(Spec):
    bridge: str
    name: str | None = None
    enabled: bool | None = None
    firewall: bool | None = True
    host_managed: bool | None = None
    mac_address: str | None = None
    mtu: int | None = None
    rate_limit: float | None = None
    vlan_id: int | None = None


class MountPoint(Spec):
    path: str
    volume: str
    path_in_datastore: str | None = None
    size: str | None = None
    acl: bool | None = None
    backup: bool | None = None
    mount_options: list[str] | None = None
    quota: bool | None = None
    read_only: bool | None = None
    replicate: bool | None = None
    shared: bool | None = None


class Features(Spec):
    fuse: bool | None = None
    keyctl: bool | None = None
    mknod: bool | None = None
    mounts: list[str] | None = None
    nesting: bool | None = None


class ContainerClone(Spec):
    vm_id: int
    datastore_id: str | None = None
    node_name: str | None = None
    full: bool | None = None


class ContainerOperatingSystem(Spec):
    template_file_id: str
    type: str | None = None


class ContainerUserAccount(UserAccount):
    username: NoUsername = None


class ContainerInitialization(Spec):
    hostname: str | None = None
    entrypoint: str | None = None
    dns: Dns | None = None
    ip_configs: list[IpConfig] | None = None
    user_account: ContainerUserAccount | None = None


class Console(Spec):
    enabled: bool | None = None
    tty_count: int | None = None
    type: str | None = None


class DevicePassthrough(Spec):
    path: str
    deny_write: bool | None = None
    uid: int | None = None
    gid: int | None = None
    mode: str | None = None


class Idmap(Spec):
    type: str
    container_id: int
    host_id: int
    size: int


class ContainerWaitForIp(Spec):
    ipv4: bool | None = None
    ipv6: bool | None = None
    cidrs: list[str] | None = None
    interfaces: list[str] | None = None
    timeout: str | None = None


class Container(Guest):
    sdk_class: ClassVar[str] = "ContainerLegacy"
    keepable: ClassVar[tuple[str, ...]] = ("started", "start_on_boot", "startup")
    ha_prefix: ClassVar[str] = "ct"

    name: str = Field(exclude=True)
    networks: list[ContainerNetwork] = Field(serialization_alias="network_interfaces")
    cpu: ContainerCpu = ContainerCpu()
    memory: ContainerMemory = ContainerMemory()
    disk: ContainerDisk = ContainerDisk()
    initialization: ContainerInitialization | None = None
    operating_system: ContainerOperatingSystem | None = None
    clone: ContainerClone | None = None
    mount_points: list[MountPoint] | None = None
    features: Features | None = None
    unprivileged: bool | None = None
    start_on_boot: bool | Keep | None = None
    startup: Startup | Keep | None = None
    template: bool | None = None

    console: Console | None = None
    delete_unreferenced_disks_on_destroy: bool | None = None
    device_passthroughs: list[DevicePassthrough] | None = None
    environment_variables: dict[str, str] | None = None
    hook_script_file_id: str | None = None
    idmaps: list[Idmap] | None = None
    migrate: bool | None = None
    purge_on_destroy: bool | None = None
    timeout_clone: int | None = None
    timeout_create: int | None = None
    timeout_delete: int | None = None
    timeout_migrate: int | None = None
    timeout_start: int | None = None
    timeout_update: int | None = None
    wait_for_ip: ContainerWaitForIp | None = None

    @model_validator(mode="after")
    def _fill_defaults(self) -> Container:
        for index, network in enumerate(self.networks):
            network.name = network.name or f"eth{index}"
        self.initialization = self.initialization or ContainerInitialization()
        self.initialization.hostname = self.initialization.hostname or self.name
        return self

    def bridges(self) -> Iterable[str]:
        return [network.bridge for network in self.networks]

    def datastores(self) -> Iterable[str | None]:
        yield self.disk.datastore
        yield self.clone.datastore_id if self.clone else None
        yield from (mount.volume.split(":", 1)[0] for mount in self.mount_points or [])

    def requires(self) -> Iterable[str | None]:
        yield from super().requires()
        yield from file_keys(self.hook_script_file_id)
        if self.operating_system:
            yield from file_keys(self.operating_system.template_file_id)
        if self.clone:
            yield f"guest:{self.clone.vm_id}"
