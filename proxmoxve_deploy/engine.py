"""Runs the Pulumi CLI and reads the stack state."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import signal
import subprocess
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import UserError

PROJECT = Path(__file__).parent / "program"
STACK = "stack"

_INTERRUPTS = (signal.SIGINT, signal.SIGTERM)


@dataclass(frozen=True)
class Deployed:
    """A resource recorded in the state."""

    urn: str
    type: str
    protect: bool
    depends_on: frozenset[str]
    created: str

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
    with _interruptible() as processes:
        process = subprocess.Popen(["pulumi", *args], cwd=PROJECT, env=environment)
        processes.append(process)
        code = process.wait()
    if code:
        raise PulumiFailed(code)


@contextlib.contextmanager
def _interruptible() -> Iterator[list[subprocess.Popen[bytes]]]:
    """On an interrupt let Pulumi finish the resource it is creating and release the lock.

    Ctrl+C in a terminal reaches Pulumi without our help, and a second one would mean "stop at
    once". Without a terminal, and on `docker stop`, only this process gets the signal.
    """

    def forward(number: int, _frame: object) -> None:
        if number == signal.SIGTERM or not sys.stdin.isatty():
            for process in processes:
                process.send_signal(signal.SIGINT)

    processes: list[subprocess.Popen[bytes]] = []
    # Before the start: a process inherits "ignore this signal", but not a handler.
    previous = {number: signal.signal(number, forward) for number in _INTERRUPTS}
    try:
        yield processes
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


def state_directory() -> Path | None:
    """Where Pulumi keeps the state, if it is a local directory."""
    backend = os.environ.get("PULUMI_BACKEND_URL", "")
    return Path(backend.removeprefix("file://")) if backend.startswith("file://") else None


def has_passphrase() -> bool:
    return bool(os.environ.get("PULUMI_CONFIG_PASSPHRASE"))


def select_stack() -> None:
    """Open the stack, creating it on the first run."""
    if directory := state_directory():
        directory.mkdir(parents=True, exist_ok=True)
    if _run("stack", "select", STACK).returncode == 0:
        return
    if not has_passphrase():
        raise UserError(
            "Задайте PULUMI_CONFIG_PASSPHRASE: этой фразой шифруются пароли в состоянии. "
            "Сохраните её, без неё состояние не открыть"
        )
    _quiet("stack", "init", STACK)


def is_locked() -> bool:
    """Whether another run works with the stack, or was killed while it did."""
    directory = state_directory()
    return bool(directory and any(directory.glob(".pulumi/locks/**/*.json")))


def interrupted() -> list[str]:
    """Names of the resources whose creation was cut short: nobody knows whether they exist."""
    return [
        operation["resource"]["urn"].rpartition("::")[2]
        for operation in _deployment().get("pending_operations") or []
        if operation["type"] == "creating"
    ]


def deployed() -> list[Deployed]:
    """Resources of the stack without the provider, in the order they were created."""
    records = _deployment().get("resources") or []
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
        created=record.get("created", ""),
    )


def code_of(resources: Iterable[Deployed]) -> str:
    """Tells these very resources from any others, also from those of a stack like this one."""
    lines = sorted(f"{resource.urn} {resource.created}" for resource in resources)
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:8]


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


def _deployment() -> dict[str, Any]:
    return json.loads(_quiet("stack", "export")).get("deployment") or {}


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["pulumi", *args], cwd=PROJECT, capture_output=True, text=True, check=False
    )


def _quiet(*args: str) -> str:
    process = _run(*args)
    if process.returncode:
        raise UserError(f"pulumi {' '.join(args)}\n{process.stderr.strip()}")
    return process.stdout
