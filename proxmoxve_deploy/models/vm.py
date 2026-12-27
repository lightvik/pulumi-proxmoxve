"""Virtual machines, including linked clones managed by the lightweight `cloned.Vm`."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import ClassVar

import yaml
from pydantic import Field, SecretStr, field_serializer, model_validator

from .base import Datastore, Keep, NoLegacy, Resource, Spec, file_keys
from .guest import Dns, Guest, IpConfig, Startup, UserAccount


class Cpu(Spec):
    cores: int = 2
    type: str = "host"
    sockets: int | None = None
    affinity: str | None = None
    architecture: str | None = None
    flags: list[str] | None = None
    hotplugged: int | None = None
    limit: float | None = None
    numa: bool | None = None
    units: int | None = None


class Memory(Spec):
    dedicated: int = 2048
    floating: int | None = None
    hugepages: str | None = None
    keep_hugepages: bool | None = None
    shared: int | None = None


class DiskSpeed(Spec):
    read: int | None = None
    read_burstable: int | None = None
    write: int | None = None
    write_burstable: int | None = None
    iops_read: int | None = None
    iops_read_burstable: int | None = None
    iops_write: int | None = None
    iops_write_burstable: int | None = None


class Disk(Spec):
    size: int
    datastore: Datastore
    interface: str | None = None
    aio: str | None = None
    backup: bool | None = None
    cache: str | None = None
    discard: str | None = "on"
    file_format: str | None = None
    file_id: str | None = None
    import_from: str | None = None
    iothread: bool | None = None
    path_in_datastore: str | None = None
    queues: int | None = None
    replicate: bool | None = None
    serial: str | None = None
    speed: DiskSpeed | None = None
    ssd: bool | None = None


class AgentWaitForIp(Spec):
    ipv4: bool | None = None
    ipv6: bool | None = None
    cidrs: list[str] | None = None
    interfaces: list[str] | None = None
    disabled: bool | None = None


class Agent(Spec):
    enabled: bool = True
    trim: bool = True
    type: str = "virtio"
    timeout: str | None = "10s"
    wait_for_ip: AgentWaitForIp | None = None


class NetworkDevice(Spec):
    bridge: str
    model: str = "virtio"
    enabled: bool | None = None
    disconnected: bool | None = None
    firewall: bool | None = True
    mac_address: str | None = None
    mtu: int | None = None
    queues: int | None = None
    rate_limit: float | None = None
    trunks: list[int] | None = None
    vlan_id: int | None = None

    @field_serializer("trunks")
    def _join_trunks(self, trunks: list[int] | None) -> str | None:
        return ";".join(map(str, trunks)) if trunks else None


class Cdrom(Spec):
    """The default is an empty drive, like in a VM created in the web interface."""

    file_id: str = "none"
    interface: str = "ide0"
    enabled: bool | None = None


class Clone(Spec):
    vm_id: int
    node_name: str | None = None
    datastore_id: str | None = None
    full: bool = True
    retries: int | None = None


class Numa(Spec):
    cpus: str
    memory: int
    device: str
    hostnodes: str | None = None
    policy: str | None = None


class TpmState(Spec):
    version: str | None = None
    datastore_id: str | None = None


class EfiDisk(Spec):
    datastore_id: str
    file_format: str | None = None
    pre_enrolled_keys: bool | None = None
    type: str | None = None


class Vga(Spec):
    type: str | None = None
    memory: int | None = None
    clipboard: str | None = None


class Watchdog(Spec):
    model: str | None = None
    action: str | None = None
    enabled: bool | None = None


class Smbios(Spec):
    manufacturer: str | None = None
    product: str | None = None
    serial: str | None = None
    uuid: str | None = None
    sku: str | None = None
    family: str | None = None
    version: str | None = None


class Rng(Spec):
    source: str
    max_bytes: int | None = None
    period: int | None = None


class Usb(Spec):
    host: str | None = None
    mapping: str | None = None
    usb3: bool | None = None


class SerialDevice(Spec):
    device: str


class Hostpci(Spec):
    device: str
    id: str | None = None
    mapping: str | None = None
    mdev: str | None = None
    pcie: bool | None = None
    rom_file: str | None = None
    rombar: bool | None = None
    xvga: bool | None = None


class AudioDevice(Spec):
    driver: str
    device: str | None = None
    enabled: bool | None = None


class AmdSev(Spec):
    type: str
    allow_smt: bool | None = None
    kernel_hashes: bool | None = None
    no_debug: bool | None = None
    no_key_sharing: bool | None = None


class Virtiofs(Spec):
    mapping: str
    cache: str | None = None
    direct_io: bool | None = None
    expose_acl: bool | None = None
    expose_xattr: bool | None = None


class OperatingSystem(Spec):
    type: str


class VmUserAccount(UserAccount):
    username: str | None = None


class Initialization(Spec):
    """cloud-init. Its drive is created next to the first disk unless `datastore` is given."""

    datastore: str | None = Field(default=None, serialization_alias="datastore_id")
    type: str | None = None
    interface: str | None = None
    file_format: str | None = None
    dns: Dns | None = None
    ip_configs: list[IpConfig] | None = None
    upgrade: bool | None = None
    user_account: VmUserAccount | None = None
    user_data_file_id: str | None = None
    vendor_data_file_id: str | None = None
    meta_data_file_id: str | None = None
    network_data_file_id: str | None = None


def _spoiled_in_yaml(password: SecretStr) -> bool:
    """Whether the text reads differently when it is put into YAML without quotes."""
    text = password.get_secret_value()
    try:
        return bool(str(yaml.safe_load(f"password: {text}")["password"]) != text)
    except yaml.YAMLError:
        return True


class Vm(Guest):
    sdk_class: ClassVar[str] = "VmLegacy"
    keepable: ClassVar[tuple[str, ...]] = ("started", "on_boot", "startup")
    ha_prefix: ClassVar[str] = "vm"

    networks: list[NetworkDevice] = Field(serialization_alias="network_devices")
    disks: list[Disk] = []
    cpu: Cpu = Cpu()
    memory: Memory = Memory()
    agent: Agent = Agent()
    bios: str = "seabios"
    cdrom: Cdrom | None = None
    clone: Clone | None = None
    initialization: Initialization | None = None
    on_boot: bool | Keep | None = None
    startup: Startup | Keep | None = None
    template: bool | None = None

    acpi: bool | None = None
    amd_sev: AmdSev | None = None
    audio_device: AudioDevice | None = None
    boot_orders: list[str] | None = None
    delete_unreferenced_disks_on_destroy: bool | None = None
    efi_disk: EfiDisk | None = None
    hook_script_file_id: str | None = None
    hostpcis: list[Hostpci] | None = None
    hotplug: str | None = None
    keyboard_layout: str | None = None
    kvm_arguments: str | None = None
    machine: str | None = None
    migrate: bool | None = None
    numas: list[Numa] | None = None
    operating_system: OperatingSystem | None = None
    purge_on_destroy: bool | None = None
    reboot: bool | None = None
    reboot_after_update: bool | None = None
    rngs: list[Rng] | None = None
    scsi_hardware: str | None = None
    serial_devices: list[SerialDevice] | None = None
    smbios: Smbios | None = None
    stop_on_destroy: bool | None = None
    tablet_device: bool | None = None
    timeout_clone: int | None = None
    timeout_create: int | None = None
    timeout_migrate: int | None = None
    timeout_move_disk: int | None = None
    timeout_reboot: int | None = None
    timeout_shutdown_vm: int | None = None
    timeout_start_vm: int | None = None
    timeout_stop_vm: int | None = None
    tpm_state: TpmState | None = None
    usbs: list[Usb] | None = None
    vga: Vga | None = None
    virtiofs: list[Virtiofs] | None = None
    watchdog: Watchdog | None = None

    @model_validator(mode="after")
    def _fill_defaults(self) -> Vm:
        self.cdrom = self.cdrom or Cdrom()
        for index, disk in enumerate(self.disks):
            disk.interface = disk.interface or f"scsi{index}"
        interfaces = Counter(disk.interface for disk in self.disks)
        if repeated := [str(name) for name, count in interfaces.items() if count > 1]:
            raise ValueError(f"интерфейс занят двумя дисками: {', '.join(repeated)}")
        if self.clone and not self.clone.node_name:
            self.clone.node_name = self.node
        if self.initialization and not self.initialization.datastore:
            self.initialization.datastore = self.disks[0].datastore if self.disks else "local"
        return self

    @model_validator(mode="after")
    def _password_reaches_cloud_init(self) -> Vm:
        """Creating a machine, Proxmox writes the password into the cloud-init YAML as it is. A
        broken YAML makes cloud-init skip all settings, and nobody reports an error.

        A clone gets the password by an update, which stores a hash. Windows reads it elsewhere.
        """
        account = self.initialization.user_account if self.initialization else None
        windows = self.operating_system and self.operating_system.type.startswith("w")
        if not account or not account.password or self.clone or windows:
            return self
        if _spoiled_in_yaml(account.password):
            raise ValueError(
                "Proxmox исказит этот пароль в cloud-init из-за специальных символов: "
                "возьмите другой или укажите его хеш из команды openssl passwd -6"
            )
        return self

    def ignore_changes(self) -> list[str]:
        # Proxmox reports default speed limits and addresses of the running guest as if they had
        # been configured.
        speeds = [f"disks[{i}].speed" for i, disk in enumerate(self.disks) if not disk.speed]
        reported = ["ipv4Addresses", "ipv6Addresses", "networkInterfaceNames", "macAddresses"]
        return super().ignore_changes() + speeds + reported

    def bridges(self) -> Iterable[str]:
        return [network.bridge for network in self.networks]

    def datastores(self) -> Iterable[str | None]:
        yield from (disk.datastore for disk in self.disks)
        for block in (self.efi_disk, self.tpm_state, self.clone):
            yield block.datastore_id if block else None
        yield self.initialization.datastore if self.initialization else None

    def requires(self) -> Iterable[str | None]:
        yield from super().requires()
        yield from file_keys(self.hook_script_file_id, self.cdrom.file_id if self.cdrom else None)
        for disk in self.disks:
            yield from file_keys(disk.file_id, disk.import_from)
        if init := self.initialization:
            yield from file_keys(
                init.user_data_file_id,
                init.vendor_data_file_id,
                init.meta_data_file_id,
                init.network_data_file_id,
            )
        if self.clone:
            yield f"guest:{self.clone.vm_id}"
        yield from (f"mapping:pci/{device.mapping}" for device in self.hostpcis or [])
        yield from (f"mapping:usb/{device.mapping}" for device in self.usbs or [])
        yield from (f"mapping:dir/{share.mapping}" for share in self.virtiofs or [])


class ClonedVmSource(Spec):
    source_vm_id: int
    source_node_name: str | None = None
    full: bool | None = None
    bandwidth_limit: int | None = None
    pool_id: str | None = None
    retries: int | None = None
    snapshot_name: str | None = None
    target_datastore: str | None = None
    target_format: str | None = None


class ClonedVm(Resource):
    """A clone that keeps the hardware of its source."""

    sdk_class: ClassVar[str] = "cloned.Vm"
    formerly: ClassVar[str] = "proxmoxve:cloned/vmLegacy:VmLegacy"
    label: ClassVar[str] = "{name}"
    keepable: ClassVar[tuple[str, ...]] = ("started",)

    name: str
    vmid: int | None = Field(default=None, serialization_alias="resource_id")
    node: str = Field(serialization_alias="node_name")
    clone: ClonedVmSource
    description: str | None = None
    tags: list[str] | None = None
    started: bool | Keep | None = None
    stop_on_destroy: bool | None = None
    purge_on_destroy: bool | None = None
    delete_unreferenced_disks_on_destroy: bool | None = None
    protect: bool = Field(default=False, exclude=True)
    legacy: NoLegacy = None

    @field_serializer("vmid")
    def _id_is_text(self, vmid: int | None) -> str | None:
        return None if vmid is None else str(vmid)

    def provides(self) -> Iterable[str]:
        return [f"guest:{self.vmid}"] if self.vmid else []

    def requires(self) -> Iterable[str | None]:
        return [
            f"guest:{self.clone.source_vm_id}",
            f"pool:{self.clone.pool_id}",
            f"storage:{self.clone.target_datastore}",
        ]
