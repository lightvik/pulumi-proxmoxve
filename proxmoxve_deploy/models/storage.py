"""Storages of the cluster and the files in them."""

from __future__ import annotations

import posixpath
from collections.abc import Iterable
from typing import ClassVar
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator

from .base import Datastore, LocalName, Node, Resource, Spec


class Retention(Spec):
    """How many backups the storage keeps."""

    keep_all: bool | None = None
    keep_last: int | None = None
    keep_hourly: int | None = None
    keep_daily: int | None = None
    keep_weekly: int | None = None
    keep_monthly: int | None = None
    keep_yearly: int | None = None
    max_protected_backups: int | None = None


class Storage(Resource):
    resource_id: str
    contents: list[str] | None = None
    nodes: list[str] | None = None
    disable: bool | None = None

    def provides(self) -> Iterable[str]:
        return [f"storage:{self.resource_id}"]


class NfsStorage(Storage):
    sdk_class: ClassVar[str] = "storage.Nfs"
    label: ClassVar[str] = "storage-nfs-{resource_id}"

    server: str
    export: str
    options: str | None = None
    preallocation: str | None = None
    snapshot_as_volume_chain: bool | None = None
    create_base_path: bool | None = None
    create_subdirs: bool | None = None
    backups: Retention | None = None


class CifsStorage(Storage):
    sdk_class: ClassVar[str] = "storage.Cifs"
    label: ClassVar[str] = "storage-cifs-{resource_id}"

    server: str
    share: str
    username: str
    password: SecretStr
    domain: str | None = None
    subdirectory: str | None = None
    options: str | None = None
    preallocation: str | None = None
    snapshot_as_volume_chain: bool | None = None
    create_base_path: bool | None = None
    create_subdirs: bool | None = None
    backups: Retention | None = None


class LvmStorage(Storage):
    sdk_class: ClassVar[str] = "storage.Lvm"
    label: ClassVar[str] = "storage-lvm-{resource_id}"

    volume_group: str
    shared: bool | None = None
    wipe_removed_volumes: bool | None = None


class LvmThinStorage(Storage):
    sdk_class: ClassVar[str] = "storage.Lvmthin"
    label: ClassVar[str] = "storage-lvmthin-{resource_id}"

    volume_group: str
    thin_pool: str


class ZfsStorage(Storage):
    sdk_class: ClassVar[str] = "storage.Zfspool"
    label: ClassVar[str] = "storage-zfspool-{resource_id}"

    zfs_pool: str
    blocksize: str | None = None
    thin_provision: bool | None = None


class PbsStorage(Storage):
    sdk_class: ClassVar[str] = "storage.Pbs"
    label: ClassVar[str] = "storage-pbs-{resource_id}"

    server: str
    datastore: str
    username: str
    password: SecretStr
    namespace: str | None = None
    fingerprint: str | None = None
    encryption_key: SecretStr | None = None
    generate_encryption_key: bool | None = None
    backups: Retention | None = None


class DirectoryStorage(Storage):
    sdk_class: ClassVar[str] = "storage.Directory"
    label: ClassVar[str] = "storage-dir-{resource_id}"

    path: str
    shared: bool | None = None
    preallocation: str | None = None
    create_base_path: bool | None = None
    create_subdirs: bool | None = None
    backups: Retention | None = None


class Storages(Spec):
    nfs: list[NfsStorage] = []
    cifs: list[CifsStorage] = []
    lvm: list[LvmStorage] = []
    lvmthin: list[LvmThinStorage] = []
    zfspool: list[ZfsStorage] = []
    pbs: list[PbsStorage] = []
    dir: list[DirectoryStorage] = []


class Download(Resource):
    """A file that a node downloads by itself."""

    sdk_class: ClassVar[str] = "download.File"
    label: ClassVar[str] = "download-{name}"

    name: LocalName
    node: Node
    datastore: Datastore
    url: str
    filename: str = Field(serialization_alias="file_name")
    content_type: str = "iso"
    checksum: str | None = None
    checksum_algorithm: str | None = None
    decompression_algorithm: str | None = None
    overwrite: bool | None = None
    overwrite_unmanaged: bool | None = None
    upload_timeout: int | None = None
    verify: bool | None = None

    def provides(self) -> Iterable[str]:
        return [f"file:{self.datastore}:{self.content_type}/{self.filename}"]

    def requires(self) -> Iterable[str]:
        return [f"storage:{self.datastore}"]


class SourceFile(Spec):
    path: str
    file_name: str | None = None
    checksum: str | None = None
    insecure: bool | None = None
    min_tls: str | None = None


class SourceRaw(Spec):
    """Content given right in the inventory. Often it is cloud-init data with passwords."""

    file_name: str
    data: SecretStr
    resize: int | None = None


class Upload(Resource):
    """A file sent to a node by the tool."""

    sdk_class: ClassVar[str] = "FileLegacy"
    label: ClassVar[str] = "upload-{name}"

    name: LocalName
    node: Node
    datastore: Datastore
    source_file: SourceFile | None = None
    source_raw: SourceRaw | None = None
    content_type: str | None = None
    file_mode: str | None = None
    overwrite: bool | None = None
    timeout_upload: int | None = None
    upload_mode: str | None = None

    @model_validator(mode="after")
    def _one_source(self) -> Upload:
        if (self.source_file is None) == (self.source_raw is None):
            raise ValueError("укажите либо source_file, либо source_raw")
        return self

    def file_name(self) -> str:
        if self.source_raw:
            return self.source_raw.file_name
        assert self.source_file
        path = self.source_file.path
        return self.source_file.file_name or posixpath.basename(urlsplit(path).path or path)

    def provides(self) -> Iterable[str]:
        # Without content_type the provider guesses it from the extension, so offer every type.
        types = (
            [self.content_type] if self.content_type else ["import", "iso", "snippets", "vztmpl"]
        )
        return [f"file:{self.datastore}:{kind}/{self.file_name()}" for kind in types]

    def requires(self) -> Iterable[str]:
        return [f"storage:{self.datastore}"]


class OciImage(Resource):
    """A container template built from an OCI image."""

    sdk_class: ClassVar[str] = "oci.Image"
    label: ClassVar[str] = "oci-image-{name}"

    name: LocalName
    node_name: str
    datastore_id: str
    reference: str
    file_name: str | None = None
    overwrite: bool | None = None
    overwrite_unmanaged: bool | None = None
    upload_timeout: int | None = None

    def provides(self) -> Iterable[str]:
        return [f"file:{self.datastore_id}:vztmpl/{self.file_name}"] if self.file_name else []

    def requires(self) -> Iterable[str]:
        return [f"storage:{self.datastore_id}"]
