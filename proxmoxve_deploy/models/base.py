"""Building blocks of the inventory models.

A model describes one resource completely: which fields the inventory accepts, how they map to the
arguments of the pulumi-proxmoxve class, which Pulumi name the resource gets, and which other
resources have to exist first. The program that registers the resources knows nothing about
particular types.
"""

from __future__ import annotations

from collections.abc import Iterable
from types import NoneType
from typing import Annotated, Any, ClassVar, Literal, Self, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

Keep = Literal["keep"]
"""Leave the setting as it is in Proxmox: it is neither set nor compared."""

LocalName = Annotated[str, Field(exclude=True)]
"""A name for the inventory and for Pulumi. Proxmox does not get it."""

Node = Annotated[str, Field(serialization_alias="node_name")]
Datastore = Annotated[str, Field(serialization_alias="datastore_id")]


class Spec(BaseModel):
    """A block of the inventory. A field it does not know is an error, not a silent no-op."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _empty_means_not_set(cls, data: Any) -> Any:
        """`field:` without a value, typical for a template loop without items, and `field: ""`.

        A field that may be None becomes None, which also switches its default off. Any other
        field takes its default, and a required one is reported as missing.
        """
        if not isinstance(data, dict):
            return data
        return {
            name: None if value == "" else value
            for name, value in data.items()
            if value not in (None, "") or cls._may_be_none(name)
        }

    @classmethod
    def _may_be_none(cls, name: str) -> bool:
        field = cls.model_fields.get(name)
        return field is None or NoneType in get_args(field.annotation)

    def sdk_args(self) -> dict[str, Any]:
        """Arguments for the SDK class, without the fields that are not set."""
        return self.model_dump(by_alias=True, exclude_none=True)


class Resource(Spec):
    """A block that becomes one Pulumi resource."""

    sdk_class: ClassVar[str]
    """Class inside pulumi_proxmoxve, for example `sdn.zone.Simple`."""

    label: ClassVar[str]
    """Pulumi resource name. Part of the state: another name means delete and create again."""

    keepable: ClassVar[tuple[str, ...]] = ()
    """Fields that accept `keep`."""

    id_field: ClassVar[str | None] = None
    """Field with the ID in Proxmox that equals `name` unless given."""

    depends_on: list[str] | None = Field(default=None, exclude=True)
    """Pulumi names of more resources to wait for, when no other field tells about them."""

    @model_validator(mode="after")
    def _id_from_name(self) -> Self:
        if self.id_field and not getattr(self, self.id_field):
            setattr(self, self.id_field, getattr(self, "name"))  # noqa: B009 (not in every model)
        return self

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


def file_keys(*file_ids: str | None) -> list[str]:
    """Requirements of references such as `local:iso/debian.iso`: the files and their storages."""
    keys = []
    for file_id in file_ids:
        if file_id and ":" in file_id:
            keys += [f"file:{file_id}", f"storage:{file_id.split(':', 1)[0]}"]
    return keys
