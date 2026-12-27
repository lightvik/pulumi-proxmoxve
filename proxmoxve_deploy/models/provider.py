"""Connection to the Proxmox VE API."""

from __future__ import annotations

from pydantic import SecretStr

from .base import Spec


class ProviderSshNode(Spec):
    name: str
    address: str
    port: int | None = None


class ProviderSsh(Spec):
    username: str | None = None
    password: SecretStr | None = None
    private_key: SecretStr | None = None
    agent: bool | None = None
    agent_forwarding: bool | None = None
    agent_socket: str | None = None
    node_address_source: str | None = None
    nodes: list[ProviderSshNode] | None = None
    root_ticket: bool | None = None
    socks5_server: str | None = None
    socks5_username: str | None = None
    socks5_password: SecretStr | None = None


class Provider(Spec):
    endpoint: str
    insecure: bool = False
    api_token: SecretStr | None = None
    username: str | None = None
    password: SecretStr | None = None
    otp: SecretStr | None = None
    min_tls: str | None = None
    tmp_dir: str | None = None
    api_headers: dict[str, SecretStr] | None = None
    ssh: ProviderSsh | None = None
