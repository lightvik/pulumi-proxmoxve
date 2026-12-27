"""Building blocks of the inventory models.

A model describes one resource completely: which fields the inventory accepts, how they map to the
arguments of the pulumi-proxmoxve class, which Pulumi name the resource gets, and which other
resources have to exist first. The program that registers the resources knows nothing about
particular types.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated, Any, ClassVar, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

Keep = Literal["keep"]
"""Leave the setting as it is in Proxmox: it is neither set nor compared."""

Node = Annotated[str, Field(serialization_alias="node_name")]
Datastore = Annotated[str, Field(serialization_alias="datastore_id")]


def removed(hint: str) -> BeforeValidator:
    """Marks a field of older versions, `Annotated[None, removed(...)]`: using it is an error that
    says what to do instead."""

    def fail(_value: Any) -> None:
        raise ValueError(hint)

    return BeforeValidator(fail)


NoLegacy = Annotated[
    None, removed("поле удалено: инструмент сам выбирает актуальный класс ресурса, уберите строку")
]


class Spec(BaseModel):
    """A block of the inventory. A field it does not know is an error, not a silent no-op."""

    model_config = ConfigDict(extra="forbid")

    def sdk_args(self) -> dict[str, Any]:
        """Arguments for the SDK class. Fields that are not set, or set to "", are omitted."""
        args: dict[str, Any] = _without_empty(self.model_dump(by_alias=True, exclude_none=True))
        return args


class Resource(Spec):
    """A block that becomes one Pulumi resource."""

    sdk_class: ClassVar[str]
    """Class inside pulumi_proxmoxve, for example `sdn.zone.Simple`."""

    label: ClassVar[str]
    """Pulumi resource name. Part of the state: another name means delete and create again."""

    formerly: ClassVar[str | None] = None
    """Type token used by older versions, so that Pulumi recognises the existing resource."""

    keepable: ClassVar[tuple[str, ...]] = ()
    """Fields that accept `keep`."""

    def resource_name(self) -> str:
        # iter() matters: dict() would take a model with a field called `keys` for a mapping.
        return self.label.format_map(dict(iter(self)))

    def kept(self) -> list[str]:
        return [name for name in self.keepable if getattr(self, name) == "keep"]

    def sdk_args(self) -> dict[str, Any]:
        return {
            name: value for name, value in super().sdk_args().items() if name not in self.kept()
        }

    def ignore_changes(self) -> list[str]:
        """Property paths, in camelCase, that Pulumi must not compare."""
        return [_camel(name) for name in self.kept()]

    def provides(self) -> Iterable[str]:
        """Keys under which other resources can require this one."""
        return ()

    def requires(self) -> Iterable[str | None]:
        """Keys of the resources that must exist first.

        Keys nobody provides are ignored: what the inventory does not describe is expected to
        exist in Proxmox already.
        """
        return ()

    def companions(self) -> Iterable[Resource]:
        """Additional resources described by the same block."""
        return ()


def _camel(name: str) -> str:
    head, *tail = name.split("_")
    return head + "".join(part.capitalize() for part in tail)


def _without_empty(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _without_empty(item) for key, item in value.items() if item != ""}
    if isinstance(value, list):
        return [_without_empty(item) for item in value]
    return value


def file_keys(*file_ids: str | None) -> list[str]:
    """Requirements of references such as `local:iso/debian.iso`: the files and their storages."""
    keys = []
    for file_id in file_ids:
        if file_id and ":" in file_id:
            keys += [f"file:{file_id}", f"storage:{file_id.split(':', 1)[0]}"]
    return keys
