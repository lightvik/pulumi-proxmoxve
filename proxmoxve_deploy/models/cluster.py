"""Cluster-wide objects: pools, HA rules, backup and replication jobs, options, mappings."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated, ClassVar

from pydantic import Field, SecretStr, field_serializer

from .base import LocalName, Resource, Spec
from .storage import OciImage

NumberOrText = Annotated[str, Field(coerce_numbers_to_str=True)]


class Pool(Resource):
    sdk_class: ClassVar[str] = "PoolLegacy"
    label: ClassVar[str] = "pool-{id}"

    id: str = Field(serialization_alias="pool_id")
    comment: str | None = None

    def provides(self) -> Iterable[str]:
        return [f"pool:{self.id}"]


class PoolMembership(Resource):
    sdk_class: ClassVar[str] = "pool.Membership"
    label: ClassVar[str] = "pool-membership-{name}"

    name: LocalName
    pool_id: str
    vm_id: int | None = None
    storage_id: str | None = None

    def requires(self) -> Iterable[str]:
        return [f"pool:{self.pool_id}", f"guest:{self.vm_id}", f"storage:{self.storage_id}"]


class HaRule(Resource):
    sdk_class: ClassVar[str] = "Harule"
    label: ClassVar[str] = "ha-rule-{name}"
    id_field: ClassVar[str] = "rule"

    name: LocalName
    rule: str | None = None
    type: str
    resources: list[str]
    affinity: str | None = None
    nodes: dict[str, int | None] | None = None
    strict: bool | None = None
    disable: bool | None = None
    comment: str | None = None

    def requires(self) -> Iterable[str]:
        return [f"ha:{resource}" for resource in self.resources]


class Fleecing(Spec):
    enabled: bool | None = None
    storage: str | None = None


class BackupPerformance(Spec):
    max_workers: int | None = None
    pbs_entries_max: int | None = None


class BackupJob(Resource):
    sdk_class: ClassVar[str] = "backup.Job"
    label: ClassVar[str] = "backup-job-{name}"
    id_field: ClassVar[str] = "resource_id"

    name: LocalName
    resource_id: str | None = None
    storage: str
    schedule: str
    comment: str | None = None
    enabled: bool | None = None
    all: bool | None = None
    vmids: list[NumberOrText] | None = None
    excludes: list[NumberOrText] | None = None
    pool: str | None = None
    node: str | None = None
    mode: str | None = None
    compress: str | None = None
    notification_mode: str | None = None
    mailnotification: str | None = None
    mailtos: list[str] | None = None
    notes_template: str | None = None
    exclude_paths: list[str] | None = None
    fleecing: Fleecing | None = None
    performance: BackupPerformance | None = None
    prune_backups: dict[str, NumberOrText] | None = None
    bwlimit: int | None = None
    ionice: int | None = None
    lockwait: int | None = None
    maxfiles: int | None = None
    pigz: int | None = None
    stopwait: int | None = None
    zstd: int | None = None
    pbs_change_detection_mode: str | None = None
    protected: bool | None = None
    remove: bool | None = None
    repeat_missed: bool | None = None
    script: str | None = None
    starttime: str | None = None
    stdexcludes: bool | None = None
    tmpdir: str | None = None

    def requires(self) -> Iterable[str]:
        guests = [f"guest:{vmid}" for vmid in [*(self.vmids or []), *(self.excludes or [])]]
        fleecing = self.fleecing.storage if self.fleecing else None
        return [f"storage:{self.storage}", f"storage:{fleecing}", f"pool:{self.pool}", *guests]


class Replication(Resource):
    sdk_class: ClassVar[str] = "Replication"
    label: ClassVar[str] = "replication-{name}"

    name: LocalName
    resource_id: str
    target: str
    type: str = "local"
    schedule: str | None = None
    rate: float | None = None
    disable: bool | None = None
    comment: str | None = None

    def requires(self) -> Iterable[str]:
        # The ID is `<vmid>-<job number>`.
        return [f"guest:{self.resource_id.rpartition('-')[0]}"]


class NextId(Spec):
    lower: int | None = None
    upper: int | None = None
    enforce: bool | None = None
    unique: bool | None = None


class Notify(Spec):
    ha_fencing_mode: str | None = None
    ha_fencing_target: str | None = None
    package_updates: str | None = None
    package_updates_target: str | None = None
    replication: str | None = None
    replication_target: str | None = None


class TagColor(Spec):
    background: str
    text: str | None = None


class TagStyle(Spec):
    case_sensitive: bool | None = None
    color_map: dict[str, TagColor] | None = None
    ordering: str | None = None
    shape: str | None = None


class UserTagAccess(Spec):
    user_allow: str | None = None
    user_allow_list: list[str] | None = Field(default=None, serialization_alias="user_allow_lists")


class ClusterOptions(Resource):
    sdk_class: ClassVar[str] = "cluster.Options"
    label: ClassVar[str] = "cluster-options"

    bandwidth_limit_clone: int | None = None
    bandwidth_limit_default: int | None = None
    bandwidth_limit_migration: int | None = None
    bandwidth_limit_move: int | None = None
    bandwidth_limit_restore: int | None = None
    console: str | None = None
    crs_ha: str | None = None
    crs_ha_rebalance_on_start: bool | None = None
    crs_ha_auto_rebalance: bool | None = None
    crs_ha_auto_rebalance_hold_duration: int | None = None
    crs_ha_auto_rebalance_margin: int | None = None
    crs_ha_auto_rebalance_method: str | None = None
    crs_ha_auto_rebalance_threshold: int | None = None
    description: str | None = None
    email_from: str | None = None
    ha_shutdown_policy: str | None = None
    http_proxy: str | None = None
    keyboard: str | None = None
    language: str | None = None
    mac_prefix: str | None = None
    max_workers: int | None = None
    migration_cidr: str | None = None
    migration_type: str | None = None
    next_id: NextId | None = None
    notify: Notify | None = None
    registered_tags: list[str] | None = None
    tag_style: TagStyle | None = None
    user_tag_access: UserTagAccess | None = None

    @field_serializer("description")
    def _end_line(self, description: str | None) -> str | None:
        """Proxmox returns the text with a line break at the end, whatever it was given."""
        return f"{description.rstrip()}\n" if description else None


class Mapping(Resource):
    """A device or a directory that has the same name on several nodes."""

    kind: ClassVar[str]

    name: str
    comment: str | None = None

    def provides(self) -> Iterable[str]:
        return [f"mapping:{self.kind}/{self.name}"]


class PciDevice(Spec):
    node: str
    id: str
    path: str
    comment: str | None = None
    iommu_group: int | None = None
    subsystem_id: str | None = None


class PciMapping(Mapping):
    sdk_class: ClassVar[str] = "hardware.mapping.Pci"
    label: ClassVar[str] = "hw-mapping-pci-{name}"
    kind: ClassVar[str] = "pci"

    mediated_devices: bool | None = None
    maps: list[PciDevice]


class UsbDevice(Spec):
    node: str
    id: str
    path: str | None = None
    comment: str | None = None


class UsbMapping(Mapping):
    sdk_class: ClassVar[str] = "hardware.mapping.Usb"
    label: ClassVar[str] = "hw-mapping-usb-{name}"
    kind: ClassVar[str] = "usb"

    maps: list[UsbDevice]


class NodeDirectory(Spec):
    node: str
    path: str


class DirMapping(Mapping):
    sdk_class: ClassVar[str] = "hardware.mapping.Dir"
    label: ClassVar[str] = "hw-mapping-dir-{name}"
    kind: ClassVar[str] = "dir"

    maps: list[NodeDirectory]


class MetricsServer(Resource):
    sdk_class: ClassVar[str] = "metrics.Server"
    label: ClassVar[str] = "metrics-server-{name}"

    name: str
    type: str
    server: str
    port: int
    disable: bool | None = None
    mtu: int | None = None
    timeout: int | None = None
    graphite_path: str | None = None
    graphite_proto: str | None = None
    influx_api_path_prefix: str | None = None
    influx_bucket: str | None = None
    influx_db_proto: str | None = None
    influx_max_body_size: int | None = None
    influx_organization: str | None = None
    influx_token: SecretStr | None = None
    influx_verify: bool | None = None
    opentelemetry_compression: str | None = None
    opentelemetry_headers: SecretStr | None = None
    opentelemetry_max_body_size: int | None = None
    opentelemetry_path: str | None = None
    opentelemetry_proto: str | None = None
    opentelemetry_resource_attributes: str | None = None
    opentelemetry_timeout: int | None = None
    opentelemetry_verify_ssl: bool | None = None


class AptRepository(Resource):
    sdk_class: ClassVar[str] = "apt.Repository"
    label: ClassVar[str] = "apt-repository-{name}"

    name: LocalName
    node: str
    file_path: str
    index: int
    enabled: bool | None = None


class ClusterMisc(Spec):
    options: ClusterOptions | None = None
    hw_mapping_pci: list[PciMapping] = []
    hw_mapping_usb: list[UsbMapping] = []
    hw_mapping_dir: list[DirMapping] = []
    metrics_servers: list[MetricsServer] = []
    oci_images: list[OciImage] = []
    apt_repositories: list[AptRepository] = []
    pool_memberships: list[PoolMembership] = []
