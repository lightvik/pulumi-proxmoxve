from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, model_validator

# ============================================================================
# PROVIDER
# ============================================================================


class ProviderSshSpec(BaseModel):
    username: str | None = None
    password: str | None = None
    private_key: str | None = None
    agent: bool | None = None


class Provider(BaseModel):
    endpoint: str
    insecure: bool = False
    api_token: str | None = None
    ssh: ProviderSshSpec | None = None


# ============================================================================
# CPU CONFIGURATION
# ============================================================================


class CpuSpec(BaseModel):
    cores: int = 2
    type: str = "host"
    sockets: int | None = None
    affinity: str | None = None
    architecture: str | None = None
    flags: str | None = None
    hotplugged: int | None = None
    limit: int | None = None
    numa: bool | None = None
    units: str | None = None


# ============================================================================
# MEMORY CONFIGURATION
# ============================================================================


class MemorySpec(BaseModel):
    dedicated: int = 2048
    floating: int | None = None
    hugepages: bool | None = None
    keep_hugepages: bool | None = None
    shared: int | None = None


# ============================================================================
# DISK CONFIGURATION
# ============================================================================


class DiskSpeedSpec(BaseModel):
    read: int | None = None
    read_burstable: int | None = None
    write: int | None = None
    write_burstable: int | None = None
    iops_read: int | None = None
    iops_read_burstable: int | None = None
    iops_write: int | None = None
    iops_write_burstable: int | None = None


class DiskSpec(BaseModel):
    size: int
    datastore: str  # maps to datastore_id in proxmox
    aio: str | None = None
    backup: bool | None = None
    cache: str | None = None
    discard: str | None = "on"  # default "on"; pass None to disable
    file_format: str | None = None
    file_id: str | None = None
    import_from: str | None = None
    iothread: bool | None = None
    path_in_datastore: str | None = None
    replicate: bool | None = None
    serial: str | None = None
    speed: DiskSpeedSpec | None = None
    ssd: bool | None = None


# ============================================================================
# AGENT CONFIGURATION
# ============================================================================


class AgentWaitForIpSpec(BaseModel):
    ipv4: bool | None = None
    ipv6: bool | None = None


class AgentSpec(BaseModel):
    enabled: bool = True
    trim: bool = True
    type: str = "virtio"
    timeout: str | None = "10s"
    wait_for_ip: AgentWaitForIpSpec | None = None


# ============================================================================
# NETWORK DEVICE CONFIGURATION
# ============================================================================


class NetworkDeviceSpec(BaseModel):
    bridge: str
    model: str = "virtio"
    enabled: bool | None = None
    disconnected: bool | None = None
    firewall: bool | None = True  # GUI default on (provider default is false)
    mac_address: str | None = None
    mtu: int | None = None
    queues: int | None = None
    rate_limit: float | None = None
    trunks: list[int] | None = None
    vlan_id: int | None = None


# ============================================================================
# CDROM CONFIGURATION
# ============================================================================


class CdromSpec(BaseModel):
    file_id: str | None = None
    interface: str | None = None
    enabled: bool | None = None


# ============================================================================
# CLONE CONFIGURATION (VM)
# ============================================================================


class CloneSpec(BaseModel):
    vm_id: int
    node_name: str | None = None
    datastore_id: str | None = None
    full: bool = True
    retries: int | None = None


# ============================================================================
# STARTUP/SHUTDOWN BEHAVIOR
# ============================================================================


class StartupSpec(BaseModel):
    order: int | None = None
    up_delay: int | None = None
    down_delay: int | None = None


# ============================================================================
# NUMA CONFIGURATION
# ============================================================================


class NumaSpec(BaseModel):
    cpus: str
    memory: int
    device: str | None = None
    hostnodes: str | None = None
    policy: str | None = None


# ============================================================================
# TPM STATE
# ============================================================================


class TpmStateSpec(BaseModel):
    version: str | None = None
    datastore_id: str | None = None


# ============================================================================
# EFI DISK (для OVMF BIOS)
# ============================================================================


class EfiDiskSpec(BaseModel):
    datastore_id: str
    file_format: str | None = None
    pre_enrolled_keys: bool | None = None
    type: str | None = None


# ============================================================================
# VGA CONFIGURATION
# ============================================================================


class VgaSpec(BaseModel):
    type: str | None = None
    memory: int | None = None
    clipboard: str | None = None


# ============================================================================
# WATCHDOG
# ============================================================================


class WatchdogSpec(BaseModel):
    model: str | None = None
    action: str | None = None
    enabled: bool | None = None


# ============================================================================
# SMBIOS (системная информация)
# ============================================================================


class SmbiosSpec(BaseModel):
    manufacturer: str | None = None
    product: str | None = None
    serial: str | None = None
    uuid: str | None = None
    sku: str | None = None
    family: str | None = None
    version: str | None = None


# ============================================================================
# RANDOM NUMBER GENERATOR
# ============================================================================


class RngSpec(BaseModel):
    source: str
    max_bytes: int | None = None
    period: int | None = None


# ============================================================================
# USB DEVICE
# ============================================================================


class UsbSpec(BaseModel):
    host: str | None = None
    mapping: str | None = None
    usb3: bool | None = None


# ============================================================================
# SERIAL DEVICE
# ============================================================================


class SerialDeviceSpec(BaseModel):
    device: str


# ============================================================================
# HOST PCI DEVICE
# ============================================================================


class HostpciSpec(BaseModel):
    device: str
    id: str | None = None
    mapping: str | None = None
    mdev: str | None = None
    pcie: bool | None = None
    rom_file: str | None = None
    rombar: bool | None = None
    xvga: bool | None = None


# ============================================================================
# AUDIO DEVICE
# ============================================================================


class AudioDeviceSpec(BaseModel):
    driver: str
    device: str | None = None
    enabled: bool | None = None


# ============================================================================
# AMD SEV (Secure Encrypted Virtualization)
# ============================================================================


class AmdSevSpec(BaseModel):
    type: str
    allow_smt: bool | None = None
    kernel_hashes: bool | None = None
    no_debug: bool | None = None
    no_key_sharing: bool | None = None


# ============================================================================
# VIRTIOFS (Shared memory filesystem)
# ============================================================================


class VirtiofSpec(BaseModel):
    mapping: str
    cache: str | None = None
    direct_io: bool | None = None
    expose_acl: bool | None = None
    expose_xattr: bool | None = None


# ============================================================================
# OPERATING SYSTEM
# ============================================================================


class OperatingSystemSpec(BaseModel):
    type: str


# ============================================================================
# INITIALIZATION / CLOUD-INIT
# ============================================================================


class InitializationDnsSpec(BaseModel):
    servers: list[str]
    domain: str | None = None


class InitializationIpConfigIpv4Spec(BaseModel):
    address: str
    gateway: str | None = None


class InitializationIpConfigIpv6Spec(BaseModel):
    address: str
    gateway: str | None = None


class InitializationIpConfigSpec(BaseModel):
    ipv4: InitializationIpConfigIpv4Spec | None = None
    ipv6: InitializationIpConfigIpv6Spec | None = None


class InitializationUserAccountSpec(BaseModel):
    username: str
    password: str | None = None
    keys: list[str] | None = None


class InitializationSpec(BaseModel):
    type: str | None = None
    interface: str | None = None
    file_format: str | None = None
    dns: InitializationDnsSpec | None = None
    ip_configs: list[InitializationIpConfigSpec] | None = None
    upgrade: bool | None = None
    user_account: InitializationUserAccountSpec | None = None
    user_data_file_id: str | None = None
    vendor_data_file_id: str | None = None
    meta_data_file_id: str | None = None
    network_data_file_id: str | None = None


class LxcInitializationSpec(BaseModel):
    hostname: str | None = None
    dns: InitializationDnsSpec | None = None
    ip_configs: list[InitializationIpConfigSpec] | None = None
    user_account: InitializationUserAccountSpec | None = None


# ============================================================================
# NETWORK — Linux bridges and VLANs on Proxmox nodes
# ============================================================================


class NetworkBridgeSpec(BaseModel):
    node: str
    name: str  # e.g. vmbr1
    address: str | None = None  # IPv4/CIDR
    address6: str | None = None  # IPv6/CIDR
    autostart: bool | None = None
    comment: str | None = None
    gateway: str | None = None
    gateway6: str | None = None
    mtu: int | None = None
    ports: list[str] | None = None
    timeout_reload: int | None = None
    vlan_aware: bool | None = None


class NetworkVlanSpec(BaseModel):
    node: str
    name: str  # e.g. ens18.10 or vlan_lab
    address: str | None = None
    address6: str | None = None
    autostart: bool | None = None
    comment: str | None = None
    gateway: str | None = None
    gateway6: str | None = None
    interface: str | None = None  # raw device (required for custom name)
    mtu: int | None = None
    timeout_reload: int | None = None
    vlan: int | None = None  # VLAN tag (required for custom name)


# ============================================================================
# NODE CONFIG — DNS, /etc/hosts, timezone
# ============================================================================


class NodeDnsSpec(BaseModel):
    node: str
    domain: str | None = None
    servers: list[str]


class NodeHostsEntrySpec(BaseModel):
    address: str
    hostnames: list[str]


class NodeHostsSpec(BaseModel):
    node: str
    entries: list[NodeHostsEntrySpec]


class NodeTimeSpec(BaseModel):
    node: str
    time_zone: str


# ============================================================================
# POOL
# ============================================================================


class PoolSpec(BaseModel):
    id: str
    comment: str | None = None


# ============================================================================
# HIGH AVAILABILITY — GROUP
# ============================================================================


class HaGroupNodeSpec(BaseModel):
    node: str
    priority: int | None = None


class HaGroupSpec(BaseModel):
    name: str
    comment: str | None = None
    nodes: list[HaGroupNodeSpec] = []
    restricted: bool | None = None
    no_failback: bool | None = None


# ============================================================================
# HIGH AVAILABILITY — PER-VM
# ============================================================================


class HaSpec(BaseModel):
    enabled: bool = True
    group: str | None = None
    state: str = "started"  # started | stopped | disabled
    max_restart: int | None = None
    max_relocate: int | None = None
    comment: str | None = None


# ============================================================================
# HIGH AVAILABILITY — RULE (fencing)
# ============================================================================


class HaRuleSpec(BaseModel):
    name: str
    resource_id: str | None = None
    affinity: str | None = None  # "required" | "preferred"
    comment: str | None = None
    disable: bool | None = None
    nodes: dict[str, int] | None = None  # {node_name: priority}
    resources: list[str] | None = None  # ["vm:100", "ct:200"]
    rule: str | None = None
    strict: bool | None = None
    type: str | None = None  # "lxc" | "qemu" | "service" | "storage"


# ============================================================================
# BACKUP JOB
# ============================================================================


class BackupJobFleecingSpec(BaseModel):
    enabled: bool | None = None
    storage: str | None = None


class BackupJobPerformanceSpec(BaseModel):
    max_workers: int | None = None
    pbs_entries_max: int | None = None


class BackupJobSpec(BaseModel):
    name: str
    resource_id: str | None = None
    storage: str | None = None
    schedule: str | None = None
    all: bool | None = None
    vmids: list[str] | None = None
    pool: str | None = None
    node: str | None = None
    enabled: bool | None = None
    mode: str | None = None  # "snapshot" | "suspend" | "stop"
    compress: str | None = None  # "0" | "1" | "gzip" | "lzo" | "zstd"
    mailnotification: str | None = None  # "always" | "failure"
    mailtos: list[str] | None = None
    notes_template: str | None = None
    exclude_paths: list[str] | None = None
    fleecing: BackupJobFleecingSpec | None = None
    performance: BackupJobPerformanceSpec | None = None
    prune_backups: dict[str, str] | None = None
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


# ============================================================================
# REPLICATION
# ============================================================================


class ReplicationSpec(BaseModel):
    name: str
    resource_id: str | None = None
    target: str | None = None
    schedule: str | None = None
    comment: str | None = None
    disable: bool | None = None
    rate: float | None = None
    type: str | None = None  # "local"


# ============================================================================
# FIREWALL
# ============================================================================


class FwLogRatelimitSpec(BaseModel):
    enabled: bool | None = None
    burst: int | None = None
    rate: str | None = None  # e.g. "1/second"


class FwRuleSpec(BaseModel):
    type: str | None = None  # "in" | "out" | "group"
    action: str | None = None  # "ACCEPT" | "DROP" | "REJECT"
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


class FwIpsetCidrSpec(BaseModel):
    name: str  # CIDR string, e.g. "10.0.0.0/8"
    comment: str | None = None
    nomatch: bool | None = None


class ClusterFirewallSpec(BaseModel):
    enabled: bool | None = None
    ebtables: bool | None = None
    forward_policy: str | None = None  # "ACCEPT" | "DROP" | "REJECT"
    input_policy: str | None = None
    output_policy: str | None = None
    log_ratelimit: FwLogRatelimitSpec | None = None


class FwSecurityGroupSpec(BaseModel):
    name: str
    comment: str | None = None
    node_name: str | None = None
    vm_id: int | None = None
    container_id: int | None = None
    rules: list[FwRuleSpec] = []


class NodeFirewallSpec(BaseModel):
    node: str
    enabled: bool | None = None
    nftables: bool | None = None
    ndp: bool | None = None
    nosmurfs: bool | None = None
    log_level_in: str | None = None
    log_level_out: str | None = None
    log_level_forward: str | None = None
    smurf_log_level: str | None = None
    tcp_flags_log_level: str | None = None
    nf_conntrack_max: int | None = None
    nf_conntrack_tcp_timeout_established: int | None = None


class FwAliasSpec(BaseModel):
    name: str
    cidr: str | None = None
    comment: str | None = None
    node_name: str | None = None
    vm_id: int | None = None
    container_id: int | None = None


class FwIpsetSpec(BaseModel):
    name: str
    comment: str | None = None
    node_name: str | None = None
    vm_id: int | None = None
    container_id: int | None = None
    cidrs: list[FwIpsetCidrSpec] = []


class FwOptionsSpec(BaseModel):
    name: str
    node_name: str | None = None
    vm_id: int | None = None
    container_id: int | None = None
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


class FwRulesSpec(BaseModel):
    name: str
    node_name: str | None = None
    vm_id: int | None = None
    container_id: int | None = None
    rules: list[FwRuleSpec] = []


class FirewallConfig(BaseModel):
    cluster: ClusterFirewallSpec | None = None
    security_groups: list[FwSecurityGroupSpec] = []
    node_firewalls: list[NodeFirewallSpec] = []
    aliases: list[FwAliasSpec] = []
    ipsets: list[FwIpsetSpec] = []
    options: list[FwOptionsSpec] = []
    rules: list[FwRulesSpec] = []


# ============================================================================
# RBAC — Roles, Groups, Users, Tokens, ACLs, Realms
# ============================================================================


class RoleSpec(BaseModel):
    name: str
    role_id: str | None = None
    privileges: list[str] | None = None


class GroupAclEntrySpec(BaseModel):
    path: str
    role_id: str
    propagate: bool | None = None


class GroupSpec(BaseModel):
    name: str
    group_id: str | None = None
    comment: str | None = None
    acls: list[GroupAclEntrySpec] = []


class UserAclEntrySpec(BaseModel):
    path: str
    role_id: str
    propagate: bool | None = None


class UserSpec(BaseModel):
    name: str
    user_id: str | None = None
    comment: str | None = None
    email: str | None = None
    enabled: bool | None = None
    expiration_date: str | None = None
    first_name: str | None = None
    groups: list[str] | None = None
    keys: str | None = None
    last_name: str | None = None
    password: str | None = None
    acls: list[UserAclEntrySpec] = []


class UserTokenSpec(BaseModel):
    name: str
    user_id: str | None = None
    token_name: str | None = None
    comment: str | None = None
    expiration_date: str | None = None
    privileges_separation: bool | None = None


class AclSpec(BaseModel):
    name: str
    path: str | None = None
    role_id: str | None = None
    user_id: str | None = None
    group_id: str | None = None
    token_id: str | None = None
    propagate: bool | None = None


class RealmLdapSpec(BaseModel):
    name: str
    realm: str | None = None
    server1: str | None = None
    server2: str | None = None
    port: int | None = None
    base_dn: str | None = None
    bind_dn: str | None = None
    bind_password: str | None = None
    user_attr: str | None = None
    user_classes: str | None = None
    group_dn: str | None = None
    group_classes: str | None = None
    group_filter: str | None = None
    group_name_attr: str | None = None
    filter: str | None = None
    sync_attributes: str | None = None
    sync_defaults_options: str | None = None
    mode: str | None = None  # "ldap" | "ldaps" | "ldap+starttls"
    ssl_version: str | None = None
    ca_path: str | None = None
    cert_path: str | None = None
    cert_key_path: str | None = None
    case_sensitive: bool | None = None
    comment: str | None = None
    default: bool | None = None
    secure: bool | None = None
    verify: bool | None = None


class RealmOpenIdSpec(BaseModel):
    name: str
    realm: str | None = None
    issuer_url: str | None = None
    client_id: str | None = None
    client_key: str | None = None
    username_claim: str | None = None
    scopes: str | None = None
    acr_values: str | None = None
    prompt: str | None = None
    groups_claim: str | None = None
    autocreate: bool | None = None
    comment: str | None = None
    default: bool | None = None
    groups_autocreate: bool | None = None
    groups_overwrite: bool | None = None
    query_userinfo: bool | None = None


class RealmSyncSpec(BaseModel):
    name: str
    realm: str | None = None
    scope: str | None = None  # "users" | "groups" | "both"
    dry_run: bool | None = None
    enable_new: bool | None = None
    full: bool | None = None
    purge: bool | None = None
    remove_vanished: str | None = None


class RbacConfig(BaseModel):
    roles: list[RoleSpec] = []
    groups: list[GroupSpec] = []
    users: list[UserSpec] = []
    user_tokens: list[UserTokenSpec] = []
    acls: list[AclSpec] = []
    realm_ldap: list[RealmLdapSpec] = []
    realm_openid: list[RealmOpenIdSpec] = []
    realm_sync: list[RealmSyncSpec] = []


# ============================================================================
# STORAGE BACKENDS
# ============================================================================


class StorageNfsSpec(BaseModel):
    resource_id: str
    server: str
    export: str
    contents: list[str] | None = (
        None  # ["images", "iso", "vztmpl", "backup", "snippets", "rootdir"]
    )
    nodes: list[str] | None = None
    disable: bool | None = None
    backups: bool | None = None
    options: str | None = None
    preallocation: str | None = None
    snapshot_as_volume_chain: bool | None = None


class StorageCifsSpec(BaseModel):
    resource_id: str
    server: str
    share: str
    username: str
    password: str
    contents: list[str] | None = None
    nodes: list[str] | None = None
    disable: bool | None = None
    backups: bool | None = None
    domain: str | None = None
    subdirectory: str | None = None
    preallocation: str | None = None
    snapshot_as_volume_chain: bool | None = None


class StorageLvmSpec(BaseModel):
    resource_id: str
    volume_group: str
    contents: list[str] | None = None
    nodes: list[str] | None = None
    disable: bool | None = None
    shared: bool | None = None
    wipe_removed_volumes: bool | None = None


class StorageLvmThinSpec(BaseModel):
    resource_id: str
    volume_group: str
    thin_pool: str
    contents: list[str] | None = None
    nodes: list[str] | None = None
    disable: bool | None = None


class StorageZfspoolSpec(BaseModel):
    resource_id: str
    zfs_pool: str
    blocksize: str | None = None
    contents: list[str] | None = None
    nodes: list[str] | None = None
    disable: bool | None = None
    thin_provision: bool | None = None


class StoragePbsSpec(BaseModel):
    resource_id: str
    server: str
    datastore: str
    username: str
    password: str
    contents: list[str] | None = None
    nodes: list[str] | None = None
    disable: bool | None = None
    backups: bool | None = None
    encryption_key: str | None = None
    fingerprint: str | None = None
    generate_encryption_key: bool | None = None
    namespace: str | None = None


class StorageDirectorySpec(BaseModel):
    resource_id: str
    path: str
    contents: list[str] | None = None
    nodes: list[str] | None = None
    disable: bool | None = None
    backups: bool | None = None
    preallocation: str | None = None
    shared: bool | None = None


class StorageConfig(BaseModel):
    nfs: list[StorageNfsSpec] = []
    cifs: list[StorageCifsSpec] = []
    lvm: list[StorageLvmSpec] = []
    lvmthin: list[StorageLvmThinSpec] = []
    zfspool: list[StorageZfspoolSpec] = []
    pbs: list[StoragePbsSpec] = []
    dir: list[StorageDirectorySpec] = []


# ============================================================================
# DOWNLOAD FILE (ISO / vztmpl / etc.)
# ============================================================================


class DownloadFileSpec(BaseModel):
    name: str
    node: str
    datastore: str
    url: str
    filename: str
    content_type: str = "iso"  # iso | vztmpl | snippets
    checksum: str | None = None
    checksum_algorithm: str | None = None
    overwrite: bool | None = None
    verify: bool | None = None
    decompression_algorithm: str | None = None


# ============================================================================
# UPLOAD FILE (загрузка с локальной машины через API)
# ============================================================================


class UploadFileSourceSpec(BaseModel):
    path: str  # путь к локальному файлу или URL
    checksum: str | None = None  # SHA256
    file_name: str | None = None  # переопределить имя файла в хранилище
    insecure: bool | None = None  # пропустить TLS-проверку для URL


class UploadFileSpec(BaseModel):
    name: str
    node: str
    datastore: str
    source_file: UploadFileSourceSpec
    content_type: str | None = None  # iso | snippets | vztmpl
    file_mode: str | None = None  # e.g. "0644"
    overwrite: bool | None = None
    timeout_upload: int | None = None  # секунды, по умолчанию 1800


# ============================================================================
# SDN — Software Defined Networking
# ============================================================================


class SdnZoneSpec(BaseModel):
    name: str
    type: str  # simple | qinq | vxlan | evpn
    comment: str | None = None
    bridge: str | None = None
    mtu: int | None = None
    nodes: list[str] | None = None


class SdnVnetSpec(BaseModel):
    name: str
    zone: str
    comment: str | None = None
    tag: int | None = None
    vlan_aware: bool | None = None


class SdnSubnetSpec(BaseModel):
    cidr: str
    vnet: str
    gateway: str | None = None
    snat: bool | None = None


class SdnApplierSpec(BaseModel):
    on_create: bool | None = None
    on_destroy: bool | None = None
    legacy: bool = False


class SdnFabricOpenfabricSpec(BaseModel):
    name: str
    csnp_interval: int | None = None
    hello_interval: int | None = None
    ip6_prefix: str | None = None
    ip_prefix: str | None = None
    legacy: bool = False


class SdnFabricOspfSpec(BaseModel):
    name: str
    area: str
    ip_prefix: str
    legacy: bool = False


class SdnFabricNodeOpenfabricSpec(BaseModel):
    fabric_id: str
    node_id: str
    interface_names: list[str]
    ip: str | None = None
    ip6: str | None = None
    legacy: bool = False


class SdnFabricNodeOspfSpec(BaseModel):
    fabric_id: str
    node_id: str
    interface_names: list[str]
    ip: str
    legacy: bool = False


class SdnConfig(BaseModel):
    zones: list[SdnZoneSpec] = []
    vnets: list[SdnVnetSpec] = []
    subnets: list[SdnSubnetSpec] = []
    applier: SdnApplierSpec | None = None
    fabric_openfabric: list[SdnFabricOpenfabricSpec] = []
    fabric_ospf: list[SdnFabricOspfSpec] = []
    fabric_node_openfabric: list[SdnFabricNodeOpenfabricSpec] = []
    fabric_node_ospf: list[SdnFabricNodeOspfSpec] = []


# ============================================================================
# LXC — CPU, MEMORY, DISK, NETWORK, FEATURES, CLONE
# ============================================================================


class LxcCpuSpec(BaseModel):
    cores: int = 1
    architecture: str | None = None
    units: int | None = None


class LxcMemorySpec(BaseModel):
    dedicated: int = 512
    swap: int | None = None


class LxcDiskSpec(BaseModel):
    size: int = 4
    datastore: str = "local"  # maps to datastore_id in proxmox
    acl: bool | None = None
    quota: bool | None = None
    replicate: bool | None = None
    mount_options: list[str] | None = None


class LxcNetworkInterfaceSpec(BaseModel):
    bridge: str
    name: str | None = None  # auto-assigned as eth{i} if None
    enabled: bool | None = None
    firewall: bool | None = True  # GUI default on (provider default is false)
    mac_address: str | None = None
    mtu: int | None = None
    rate_limit: float | None = None  # MB/s
    vlan_id: int | None = None


class LxcMountPointSpec(BaseModel):
    path: str
    volume: str
    acl: bool | None = None
    backup: bool | None = None
    mount_options: list[str] | None = None
    quota: bool | None = None
    read_only: bool | None = None
    replicate: bool | None = None
    shared: bool | None = None
    size: str | None = None  # e.g. "10G"


class LxcFeaturesSpec(BaseModel):
    fuse: bool | None = None
    keyctl: bool | None = None
    mounts: list[str] | None = None  # ["cifs", "nfs"]
    nesting: bool | None = None


class LxcCloneSpec(BaseModel):
    vm_id: int
    datastore_id: str | None = None
    node_name: str | None = None


class LxcOperatingSystemSpec(BaseModel):
    template_file_id: str
    type: str | None = None  # ubuntu | debian | alpine | etc.


# ============================================================================
# VM SPECIFICATION
# ============================================================================


class VMSpec(BaseModel):
    name: str
    vmid: int
    node: str
    networks: list[NetworkDeviceSpec]
    description: str | None = None
    cpu: CpuSpec = CpuSpec()
    memory: MemorySpec = MemorySpec()
    disks: list[DiskSpec] = []
    bios: str = "seabios"
    agent: AgentSpec = AgentSpec()
    acpi: bool | None = None
    amd_sev: AmdSevSpec | None = None
    audio_device: AudioDeviceSpec | None = None
    boot_orders: list[str] | None = None
    cdrom: CdromSpec | None = None
    delete_unreferenced_disks_on_destroy: bool | None = None
    efi_disk: EfiDiskSpec | None = None
    hook_script_file_id: str | None = None
    hostpcis: list[HostpciSpec] | None = None
    hotplug: str | None = None
    keyboard_layout: str | None = None
    kvm_arguments: str | None = None
    machine: str | None = None
    migrate: bool | None = None
    on_boot: bool | Literal["keep"] | None = None
    operating_system: OperatingSystemSpec | None = None
    pool_id: str | None = None
    protection: bool | None = None
    purge_on_destroy: bool | None = None
    reboot: bool | None = None
    reboot_after_update: bool | None = None
    rngs: list[RngSpec] | None = None
    scsi_hardware: str | None = None
    serial_devices: list[SerialDeviceSpec] | None = None
    smbios: SmbiosSpec | None = None
    startup: StartupSpec | Literal["keep"] | None = None
    stop_on_destroy: bool | None = None
    tablet_device: bool | None = None
    tags: list[str] | None = None
    template: bool | None = None
    timeout_clone: int | None = None
    timeout_create: int | None = None
    timeout_migrate: int | None = None
    timeout_move_disk: int | None = None
    timeout_reboot: int | None = None
    timeout_shutdown_vm: int | None = None
    timeout_start_vm: int | None = None
    timeout_stop_vm: int | None = None
    tpm_state: TpmStateSpec | None = None
    usbs: list[UsbSpec] | None = None
    vga: VgaSpec | None = None
    virtiofs: list[VirtiofSpec] | None = None
    watchdog: WatchdogSpec | None = None
    numas: list[NumaSpec] | None = None
    started: bool | Literal["keep"] | None = None
    initialization: InitializationSpec | None = None
    ha: HaSpec | None = None
    clone: CloneSpec | None = None


# ============================================================================
# CLONED VM (облегчённый ресурс cloned.Vm / cloned.VmLegacy)
# ============================================================================


class ClonedVmCloneSpec(BaseModel):
    source_vm_id: int
    bandwidth_limit: int | None = None
    full: bool | None = None
    pool_id: str | None = None
    retries: int | None = None
    snapshot_name: str | None = None
    source_node_name: str | None = None  # нода-источник шаблона
    target_datastore: str | None = None
    target_format: str | None = None  # raw | qcow2


class ClonedVmSpec(BaseModel):
    name: str
    node: str
    clone: ClonedVmCloneSpec
    description: str | None = None
    tags: list[str] = []
    started: bool | Literal["keep"] | None = None
    stop_on_destroy: bool | None = None
    purge_on_destroy: bool | None = None
    delete_unreferenced_disks_on_destroy: bool | None = None
    legacy: bool = True  # True → cloned.VmLegacy, False → cloned.Vm


# ============================================================================
# LXC CONTAINER SPECIFICATION
# ============================================================================


class LxcSpec(BaseModel):
    name: str
    vmid: int
    node: str
    networks: list[LxcNetworkInterfaceSpec]
    description: str | None = None
    cpu: LxcCpuSpec = LxcCpuSpec()
    memory: LxcMemorySpec = LxcMemorySpec()
    disk: LxcDiskSpec = LxcDiskSpec()
    initialization: LxcInitializationSpec | None = None
    operating_system: LxcOperatingSystemSpec | None = None
    mount_points: list[LxcMountPointSpec] | None = None
    features: LxcFeaturesSpec | None = None
    clone: LxcCloneSpec | None = None
    unprivileged: bool | None = None
    start_on_boot: bool | Literal["keep"] | None = None
    startup: StartupSpec | Literal["keep"] | None = None
    pool_id: str | None = None
    protection: bool | None = None
    started: bool | Literal["keep"] | None = None
    tags: list[str] | None = None
    template: bool | None = None
    hook_script_file_id: str | None = None
    timeout_clone: int | None = None
    timeout_create: int | None = None
    timeout_delete: int | None = None
    timeout_start: int | None = None
    timeout_update: int | None = None


# ============================================================================
# ACME — DNS-плагины, аккаунты, сертификаты
# ============================================================================


class AcmeDnsPluginSpec(BaseModel):
    name: str  # Pulumi resource name (becomes plugin id)
    plugin: str | None = None  # lego plugin name, e.g. "cloudflare"
    api: str | None = None  # API type, e.g. "dns"
    data: dict[str, str] | None = None  # plugin-specific key/value config
    disable: bool | None = None
    validation_delay: int | None = None  # seconds
    digest: str | None = None


class AcmeAccountSpec(BaseModel):
    name: str  # account name in Proxmox
    contact: str | None = None  # mailto:admin@example.com
    directory: str | None = None  # CA directory URL (Let's Encrypt = default)
    eab_hmac_key: str | None = None  # External Account Binding HMAC key
    eab_kid: str | None = None  # External Account Binding key ID
    tos: str | None = None  # Terms of Service URL


class AcmeCertDomainSpec(BaseModel):
    domain: str  # e.g. "pve.example.com"
    plugin: str | None = None  # DNS plugin name (DNS-01) or omit for HTTP-01
    alias: str | None = None  # alias domain for DNS validation


class AcmeCertificateSpec(BaseModel):
    name: str  # Pulumi resource name
    node_name: str
    account: str | None = None  # ACME account name
    domains: list[AcmeCertDomainSpec] = []
    force: bool | None = None
    legacy: bool = False  # True → acme.CertificateLegacy


class NodeCertificateSpec(BaseModel):
    name: str  # Pulumi resource name
    node_name: str
    certificate: str | None = None  # PEM certificate
    certificate_chain: str | None = None
    private_key: str | None = None
    overwrite: bool | None = None


class AcmeConfig(BaseModel):
    dns_plugins: list[AcmeDnsPluginSpec] = []
    accounts: list[AcmeAccountSpec] = []
    certificates: list[AcmeCertificateSpec] = []
    node_certificates: list[NodeCertificateSpec] = []


# ============================================================================
# CLUSTER MISC — Options, Hardware Mappings, Metrics, OCI, APT, Pool Membership
# ============================================================================


class ClusterOptionsNextIdSpec(BaseModel):
    lower: int | None = None
    upper: int | None = None


class ClusterOptionsNotifySpec(BaseModel):
    ha_fencing_mode: str | None = None
    ha_fencing_target: str | None = None
    package_updates: str | None = None  # "auto" | "always" | "never"
    package_updates_target: str | None = None
    replication: str | None = None  # "always" | "never"
    replication_target: str | None = None


class ClusterOptionsSpec(BaseModel):
    bandwidth_limit_clone: int | None = None
    bandwidth_limit_default: int | None = None
    bandwidth_limit_migration: int | None = None
    bandwidth_limit_move: int | None = None
    bandwidth_limit_restore: int | None = None
    console: str | None = None  # "applet" | "html5" | "vv" | "xtermjs"
    crs_ha: str | None = None  # "static" | "basic"
    crs_ha_rebalance_on_start: bool | None = None
    description: str | None = None
    email_from: str | None = None
    ha_shutdown_policy: str | None = None  # "freeze" | "failover" | "conditional" | "migrate"
    http_proxy: str | None = None
    keyboard: str | None = None
    language: str | None = None
    mac_prefix: str | None = None
    max_workers: int | None = None
    migration_cidr: str | None = None
    migration_type: str | None = None  # "secure" | "unsecure"
    next_id: ClusterOptionsNextIdSpec | None = None
    notify: ClusterOptionsNotifySpec | None = None


class HwPciMapSpec(BaseModel):
    id: str  # PCI device ID, e.g. "0000:01:00.0"
    node: str
    path: str
    comment: str | None = None
    iommu_group: int | None = None
    subsystem_id: str | None = None


class HwMappingPciSpec(BaseModel):
    name: str
    comment: str | None = None
    mediated_devices: bool | None = None
    maps: list[HwPciMapSpec] = []
    legacy: bool = False  # True → PciLegacy, False → Pci


class HwUsbMapSpec(BaseModel):
    id: str  # USB device ID, e.g. "1234:5678"
    node: str
    comment: str | None = None
    path: str | None = None  # optional port path


class HwMappingUsbSpec(BaseModel):
    name: str
    comment: str | None = None
    maps: list[HwUsbMapSpec] = []
    legacy: bool = False  # True → UsbLegacy, False → Usb


class HwDirMapSpec(BaseModel):
    node: str
    path: str  # POSIX-путь на ноде, например /mnt/data


class HwMappingDirSpec(BaseModel):
    name: str
    comment: str | None = None
    maps: list[HwDirMapSpec] = []
    legacy: bool = False  # True → DirLegacy, False → Dir


class MetricsServerSpec(BaseModel):
    name: str
    disable: bool | None = None
    graphite_path: str | None = None
    graphite_proto: str | None = None  # "udp" | "tcp"
    influx_api_path_prefix: str | None = None
    influx_bucket: str | None = None
    influx_db_proto: str | None = None
    influx_max_body_size: int | None = None
    influx_organization: str | None = None
    influx_token: str | None = None
    influx_verify: bool | None = None
    mtu: int | None = None
    opentelemetry_compression: str | None = None
    opentelemetry_headers: str | None = None
    opentelemetry_max_body_size: int | None = None
    opentelemetry_path: str | None = None
    opentelemetry_proto: str | None = None
    opentelemetry_resource_attributes: str | None = None
    opentelemetry_timeout: int | None = None
    opentelemetry_verify_ssl: bool | None = None
    port: int | None = None
    server: str | None = None
    timeout: int | None = None
    type: str | None = None  # "graphite" | "influxdb" | "opentelemetry"


class OciImageSpec(BaseModel):
    name: str
    node_name: str
    datastore_id: str
    reference: str  # e.g. "docker.io/library/alpine:latest"
    file_name: str | None = None
    overwrite: bool | None = None
    overwrite_unmanaged: bool | None = None
    upload_timeout: int | None = None


class AptRepositorySpec(BaseModel):
    name: str
    node: str
    file_path: str  # e.g. "/etc/apt/sources.list.d/pve.list"
    index: int  # 0-based index within the file
    enabled: bool | None = None


class PoolMembershipSpec(BaseModel):
    name: str
    pool_id: str
    vm_id: int | None = None
    storage_id: str | None = None


class ClusterMiscConfig(BaseModel):
    options: ClusterOptionsSpec | None = None
    hw_mapping_pci: list[HwMappingPciSpec] = []
    hw_mapping_usb: list[HwMappingUsbSpec] = []
    hw_mapping_dir: list[HwMappingDirSpec] = []
    metrics_servers: list[MetricsServerSpec] = []
    oci_images: list[OciImageSpec] = []
    apt_repositories: list[AptRepositorySpec] = []
    pool_memberships: list[PoolMembershipSpec] = []


# ============================================================================
# INVENTORY (главная модель)
# ============================================================================


class Inventory(BaseModel):
    provider: Provider
    vms: list[VMSpec] = []
    containers: list[LxcSpec] = []
    pools: list[PoolSpec] = []
    ha_groups: list[HaGroupSpec] = []
    ha_rules: list[HaRuleSpec] = []
    backups: list[BackupJobSpec] = []
    replications: list[ReplicationSpec] = []
    rbac: RbacConfig | None = None
    firewall: FirewallConfig | None = None
    acme: AcmeConfig | None = None
    cluster_misc: ClusterMiscConfig | None = None
    downloads: list[DownloadFileSpec] = []
    uploads: list[UploadFileSpec] = []
    cloned_vms: list[ClonedVmSpec] = []
    sdn: SdnConfig | None = None
    network_bridges: list[NetworkBridgeSpec] = []
    network_vlans: list[NetworkVlanSpec] = []
    node_dns: list[NodeDnsSpec] = []
    node_hosts: list[NodeHostsSpec] = []
    node_time: list[NodeTimeSpec] = []
    storages: StorageConfig | None = None

    @model_validator(mode="after")
    def validate_ha_groups(self) -> Inventory:
        ha_group_names = {g.name for g in self.ha_groups}
        for vm in self.vms:
            if vm.ha and vm.ha.group and vm.ha.group not in ha_group_names:
                raise ValueError(f"VM '{vm.name}': ha.group '{vm.ha.group}' not found in ha_groups")
        return self
