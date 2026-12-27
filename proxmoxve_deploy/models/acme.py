"""Certificates of the nodes."""

from __future__ import annotations

from collections.abc import Iterable
from typing import ClassVar

from pydantic import Field, SecretStr, model_validator

from .base import NoLegacy, Resource, Spec


class DnsPlugin(Resource):
    sdk_class: ClassVar[str] = "acme.dns.Plugin"
    label: ClassVar[str] = "acme-dns-plugin-{name}"

    name: str = Field(exclude=True)
    plugin: str | None = None
    api: str
    data: dict[str, SecretStr] | None = None
    disable: bool | None = None
    validation_delay: int | None = None
    digest: str | None = None

    @model_validator(mode="after")
    def _plugin_from_name(self) -> DnsPlugin:
        self.plugin = self.plugin or self.name
        return self

    def provides(self) -> Iterable[str]:
        return [f"acme-plugin:{self.plugin}"]


class AcmeAccount(Resource):
    sdk_class: ClassVar[str] = "acme.Account"
    label: ClassVar[str] = "acme-account-{name}"

    name: str
    contact: str
    directory: str | None = None
    eab_hmac_key: SecretStr | None = None
    eab_kid: SecretStr | None = None
    tos: str | None = None

    def provides(self) -> Iterable[str]:
        return [f"acme-account:{self.name}"]


class CertificateDomain(Spec):
    domain: str
    plugin: str | None = None
    alias: str | None = None


class AcmeCertificate(Resource):
    sdk_class: ClassVar[str] = "acme.Certificate"
    formerly: ClassVar[str] = "proxmoxve:acme/certificateLegacy:CertificateLegacy"
    label: ClassVar[str] = "acme-cert-{name}"

    name: str = Field(exclude=True)
    node_name: str
    account: str
    domains: list[CertificateDomain]
    force: bool | None = None
    legacy: NoLegacy = None

    def requires(self) -> Iterable[str]:
        plugins = (f"acme-plugin:{domain.plugin}" for domain in self.domains)
        return [f"acme-account:{self.account}", *plugins]


class NodeCertificate(Resource):
    """A certificate issued elsewhere."""

    sdk_class: ClassVar[str] = "CertificateLegacy"
    label: ClassVar[str] = "node-cert-{name}"

    name: str = Field(exclude=True)
    node_name: str
    certificate: str
    certificate_chain: str | None = None
    private_key: SecretStr
    overwrite: bool | None = None


class Acme(Spec):
    dns_plugins: list[DnsPlugin] = []
    accounts: list[AcmeAccount] = []
    certificates: list[AcmeCertificate] = []
    node_certificates: list[NodeCertificate] = []
