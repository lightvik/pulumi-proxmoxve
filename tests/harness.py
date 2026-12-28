"""Runs the Pulumi program against a mock engine and records what it registers."""

from __future__ import annotations

import asyncio
import json
import runpy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pulumi
from pulumi.runtime import mocks, rpc
from pulumi.runtime.stack import run_pulumi_func

ROOT = Path(__file__).resolve().parent.parent
PROGRAM = ROOT / "proxmoxve_deploy" / "program" / "__main__.py"

# Pulumi keeps futures of the root stack between runs, so every run needs the same loop.
_LOOP = asyncio.new_event_loop()

_SECRET_MARK = "4dabf18193072939515e22adb298388d"


@dataclass
class Registered:
    """One resource registration as the Pulumi engine receives it."""

    type: str
    name: str
    inputs: dict[str, Any]
    ignore_changes: list[str]
    depends_on: list[str]
    protect: bool
    delete_before_replace: bool
    old_names: list[str]


class _Echo(pulumi.runtime.Mocks):
    def new_resource(self, args: pulumi.runtime.MockResourceArgs) -> tuple[str, dict]:
        return f"{args.name}-id", args.inputs

    def call(self, args: pulumi.runtime.MockCallArgs) -> dict:
        return {}


class _Recorder(mocks.MockMonitor):
    def __init__(self) -> None:
        super().__init__(_Echo())
        self.requests: list[Any] = []

    def RegisterResource(self, request: Any) -> Any:  # noqa: N802 (gRPC method name)
        if request.custom:
            self.requests.append(request)
        return super().RegisterResource(request)


def _plain(value: Any) -> Any:
    """Make secrets and whole numbers readable: {"$secret": value}, 2 instead of 2.0."""
    if isinstance(value, dict):
        if _SECRET_MARK in value:
            return {"$secret": _plain(value["value"])}
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def run_program(
    inventory: Path, monkeypatch: Any, old_names: dict[str, str] | None = None
) -> dict[str, Registered]:
    """Run the program with the given inventory. Keys of the result are Pulumi resource names."""
    monkeypatch.setenv("INVENTORY", str(inventory))
    monkeypatch.setenv("OLD_NAMES", json.dumps(old_names or {}))
    recorder = _Recorder()

    async def main() -> None:
        mocks.set_mocks(_Echo(), monitor=recorder)
        await run_pulumi_func(lambda: runpy.run_path(str(PROGRAM), run_name="__main__") and None)

    _LOOP.run_until_complete(main())

    result: dict[str, Registered] = {}
    for request in recorder.requests:
        assert request.name not in result, f"duplicate resource name {request.name}"
        result[request.name] = Registered(
            type=request.type,
            name=request.name,
            inputs=_plain(rpc.deserialize_properties(request.object)),
            ignore_changes=list(request.ignoreChanges),
            depends_on=sorted(urn.split("::")[-1] for urn in request.dependencies),
            protect=request.protect,
            delete_before_replace=request.deleteBeforeReplace,
            old_names=[alias.spec.name for alias in request.aliases if alias.spec.name],
        )
    return result
