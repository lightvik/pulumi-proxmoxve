"""Runs the Pulumi CLI and reads the stack state."""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import UserError

PROJECT = Path(__file__).parent / "program"
STACK = "stack"


@dataclass(frozen=True)
class Deployed:
    """A resource recorded in the state."""

    urn: str
    type: str
    protect: bool
    depends_on: frozenset[str]

    @property
    def name(self) -> str:
        return self.urn.rpartition("::")[2]

    @property
    def title(self) -> str:
        return f"{self.name}  [{self.type.rpartition(':')[2]}]"


class PulumiFailed(Exception):
    """Pulumi has already printed the reason."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def pulumi(*args: str, inventory: Path | None = None) -> None:
    """Run a command and show its output."""
    environment = {**os.environ, "INVENTORY": str(inventory)} if inventory else None
    process = subprocess.run(["pulumi", *args], cwd=PROJECT, env=environment, check=False)
    if process.returncode:
        raise PulumiFailed(process.returncode)


def select_stack() -> None:
    """Open the stack, creating it on the first run."""
    backend = os.environ.get("PULUMI_BACKEND_URL", "")
    if backend.startswith("file://"):
        Path(backend.removeprefix("file://")).mkdir(parents=True, exist_ok=True)
    _quiet("stack", "select", "--create", STACK)


def deployed() -> list[Deployed]:
    """Resources of the stack without the provider, in the order they were created."""
    state = json.loads(_quiet("stack", "export"))
    records = (state.get("deployment") or {}).get("resources") or []
    return [
        _read(record)
        for record in records
        if not record["type"].startswith("pulumi:") and not record.get("delete")
    ]


def _read(record: dict[str, Any]) -> Deployed:
    return Deployed(
        urn=record["urn"],
        type=record["type"],
        protect=record.get("protect", False),
        depends_on=frozenset(record.get("dependencies") or []),
    )


def with_dependents(chosen: Iterable[Deployed], resources: Iterable[Deployed]) -> list[Deployed]:
    """The chosen resources and everything that relies on them."""
    result = {resource.urn: resource for resource in chosen}
    for resource in resources:  # dependencies always come first
        if resource.depends_on & result.keys():
            result[resource.urn] = resource
    return list(result.values())


def kept_by_protection(resources: list[Deployed]) -> list[Deployed]:
    """Protected resources and what they rely on: `destroy` leaves them alone."""
    kept: dict[str, Deployed] = {}
    needed: set[str] = set()
    for resource in reversed(resources):
        if resource.protect or resource.urn in needed:
            kept[resource.urn] = resource
            needed |= resource.depends_on
    return [resource for resource in resources if resource.urn in kept]


def _quiet(*args: str) -> str:
    process = subprocess.run(
        ["pulumi", *args], cwd=PROJECT, capture_output=True, text=True, check=False
    )
    if process.returncode:
        raise UserError(f"pulumi {' '.join(args)}\n{process.stderr.strip()}")
    return process.stdout
