"""Users, groups, roles, permissions and authentication realms."""

from __future__ import annotations

from collections.abc import Iterable
from typing import ClassVar

from pydantic import Field, PrivateAttr, SecretStr, model_validator

from .base import Resource, Spec


class Role(Resource):
    sdk_class: ClassVar[str] = "RoleLegacy"
    label: ClassVar[str] = "role-{name}"

    name: str = Field(exclude=True)
    role_id: str | None = None
    privileges: list[str]

    @model_validator(mode="after")
    def _id_from_name(self) -> Role:
        self.role_id = self.role_id or self.name
        return self

    def provides(self) -> Iterable[str]:
        return [f"role:{self.role_id}"]


class Acl(Resource):
    sdk_class: ClassVar[str] = "Acl"
    formerly: ClassVar[str] = "proxmoxve:index/aclLegacy:AclLegacy"
    label: ClassVar[str] = "acl-{name}"

    name: str = Field(exclude=True)
    path: str
    role_id: str
    user_id: str | None = None
    group_id: str | None = None
    token_id: str | None = None
    propagate: bool | None = None

    @model_validator(mode="after")
    def _one_subject(self) -> Acl:
        if sum(map(bool, (self.user_id, self.group_id, self.token_id))) != 1:
            raise ValueError("укажите ровно одно из полей: user_id, group_id, token_id")
        return self

    def requires(self) -> Iterable[str]:
        return [
            f"role:{self.role_id}",
            f"user:{self.user_id}",
            f"group:{self.group_id}",
            f"token:{self.token_id}",
        ]


class AclEntry(Spec):
    path: str
    role_id: str
    propagate: bool | None = None


class AclSubject(Resource):
    """A user or a group. Its permissions are either here, in `acls`, or in `rbac.acls`."""

    subject: ClassVar[str]

    name: str = Field(exclude=True)
    comment: str | None = None
    acls: list[AclEntry] | None = None

    _acls_elsewhere: bool = PrivateAttr(default=False)

    def subject_id(self) -> str:
        raise NotImplementedError

    def ignore_changes(self) -> list[str]:
        # The provider reads all permissions of the subject and would remove those of rbac.acls.
        return ["acls"] if self._acls_elsewhere else []

    def provides(self) -> Iterable[str]:
        return [f"{self.subject}:{self.subject_id()}"]

    def requires(self) -> Iterable[str]:
        return [f"role:{entry.role_id}" for entry in self.acls or []]


class Group(AclSubject):
    sdk_class: ClassVar[str] = "GroupLegacy"
    label: ClassVar[str] = "group-{name}"
    subject: ClassVar[str] = "group"

    group_id: str | None = None

    @model_validator(mode="after")
    def _id_from_name(self) -> Group:
        self.group_id = self.group_id or self.name
        return self

    def subject_id(self) -> str:
        return self.group_id or self.name


class User(AclSubject):
    sdk_class: ClassVar[str] = "UserLegacy"
    label: ClassVar[str] = "user-{name}"
    subject: ClassVar[str] = "user"

    user_id: str | None = None
    email: str | None = None
    enabled: bool | None = None
    expiration_date: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    groups: list[str] | None = None
    keys: str | None = None
    password: SecretStr | None = None

    @model_validator(mode="after")
    def _id_from_name(self) -> User:
        self.user_id = self.user_id or self.name
        if "@" not in self.user_id:
            raise ValueError(f"user_id пишется с областью: {self.user_id}@pve")
        return self

    def subject_id(self) -> str:
        return self.user_id or self.name

    def requires(self) -> Iterable[str]:
        realm = self.subject_id().rpartition("@")[2]
        groups = (f"group:{group}" for group in self.groups or [])
        return [*super().requires(), f"realm:{realm}", *groups]


class UserToken(Resource):
    sdk_class: ClassVar[str] = "user.Token"
    label: ClassVar[str] = "user-token-{name}"

    name: str = Field(exclude=True)
    user_id: str
    token_name: str | None = None
    comment: str | None = None
    expiration_date: str | None = None
    privileges_separation: bool | None = None

    @model_validator(mode="after")
    def _token_from_name(self) -> UserToken:
        self.token_name = self.token_name or self.name
        return self

    def provides(self) -> Iterable[str]:
        return [f"token:{self.user_id}!{self.token_name}"]

    def requires(self) -> Iterable[str]:
        return [f"user:{self.user_id}"]


class Realm(Resource):
    name: str = Field(exclude=True)
    realm: str | None = None
    comment: str | None = None
    default: bool | None = None

    @model_validator(mode="after")
    def _realm_from_name(self) -> Realm:
        self.realm = self.realm or self.name
        return self

    def provides(self) -> Iterable[str]:
        return [f"realm:{self.realm}"]


class LdapRealm(Realm):
    sdk_class: ClassVar[str] = "realm.Ldap"
    label: ClassVar[str] = "realm-ldap-{name}"

    server1: str
    server2: str | None = None
    port: int | None = None
    base_dn: str
    bind_dn: str | None = None
    bind_password: SecretStr | None = None
    user_attr: str | None = None
    user_classes: str | None = None
    group_dn: str | None = None
    group_classes: str | None = None
    group_filter: str | None = None
    group_name_attr: str | None = None
    filter: str | None = None
    sync_attributes: str | None = None
    sync_defaults_options: str | None = None
    mode: str | None = None
    ssl_version: str | None = None
    ca_path: str | None = None
    cert_path: str | None = None
    cert_key_path: str | None = None
    case_sensitive: bool | None = None
    secure: bool | None = None
    verify: bool | None = None


class OpenIdRealm(Realm):
    sdk_class: ClassVar[str] = "realm.Openid"
    label: ClassVar[str] = "realm-openid-{name}"

    issuer_url: str
    client_id: str
    client_key: SecretStr | None = None
    username_claim: str | None = None
    scopes: str | None = None
    acr_values: str | None = None
    audiences: str | None = None
    prompt: str | None = None
    groups_claim: str | None = None
    autocreate: bool | None = None
    groups_autocreate: bool | None = None
    groups_overwrite: bool | None = None
    query_userinfo: bool | None = None


class RealmSync(Resource):
    sdk_class: ClassVar[str] = "realm.Sync"
    label: ClassVar[str] = "realm-sync-{name}"

    name: str = Field(exclude=True)
    realm: str | None = None
    scope: str | None = None
    dry_run: bool | None = None
    enable_new: bool | None = None
    full: bool | None = None
    purge: bool | None = None
    remove_vanished: str | None = None

    @model_validator(mode="after")
    def _realm_from_name(self) -> RealmSync:
        self.realm = self.realm or self.name
        return self

    def requires(self) -> Iterable[str]:
        return [f"realm:{self.realm}"]


class Rbac(Spec):
    roles: list[Role] = []
    groups: list[Group] = []
    users: list[User] = []
    user_tokens: list[UserToken] = []
    acls: list[Acl] = []
    realm_ldap: list[LdapRealm] = []
    realm_openid: list[OpenIdRealm] = []
    realm_sync: list[RealmSync] = []

    @model_validator(mode="after")
    def _permissions_in_one_place(self) -> Rbac:
        listed = {("user", acl.user_id) for acl in self.acls}
        listed |= {("group", acl.group_id) for acl in self.acls}
        for item in (*self.users, *self.groups):
            if (item.subject, item.subject_id()) not in listed:
                continue
            if item.acls:
                raise ValueError(
                    f"права {item.subject_id()} заданы в двух местах и отменяли бы друг друга: "
                    "оставьте их либо в acls у пользователя или группы, либо в rbac.acls"
                )
            item._acls_elsewhere = True
        return self
