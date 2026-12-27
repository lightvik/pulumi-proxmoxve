from __future__ import annotations

import json
import stat
import subprocess
from pathlib import Path
from typing import Any

import pytest

from proxmoxve_deploy import commands, engine
from proxmoxve_deploy.__main__ import main

STATE = {
    # name: (depends on, protected)
    "pool-prod": ((), False),
    "pool-test": ((), False),
    "db": (("pool-prod",), True),
    "web": (("pool-prod",), False),
    "ha-resource-web": (("web",), False),
}


def _urn(name: str) -> str:
    return f"urn:pulumi:stack::proxmoxve-project::proxmoxve:x:X::{name}"


class Pulumi:
    """Stands in for the Pulumi CLI."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.fail: str | None = None

    def __call__(self, command: list[str], **_options: Any) -> subprocess.CompletedProcess[str]:
        assert command[0] == "pulumi"
        self.calls.append(command[1:])
        resources = [{"urn": _urn("proxmox"), "type": "pulumi:providers:proxmoxve"}] + [
            {
                "urn": _urn(name),
                "type": "proxmoxve:x:X",
                "protect": protect,
                "dependencies": [_urn(item) for item in depends_on],
            }
            for name, (depends_on, protect) in STATE.items()
        ]
        output = json.dumps({"deployment": {"resources": resources}})
        code = 255 if command[1] == self.fail else 0
        return subprocess.CompletedProcess(command, code, stdout=output, stderr="")

    @property
    def verbs(self) -> list[str]:
        return [call[0] for call in self.calls if call[0] != "stack"]


@pytest.fixture
def pulumi(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Pulumi:
    fake = Pulumi()
    monkeypatch.setattr(subprocess, "run", fake)
    monkeypatch.setenv("PULUMI_BACKEND_URL", f"file://{tmp_path}/pulumi-state")
    monkeypatch.setattr(commands, "INVENTORY", tmp_path / "inventory.yaml")
    monkeypatch.setattr(commands, "TEMPLATE", tmp_path / "inventory.yaml.j2")
    commands.TEMPLATE.write_text("provider: {endpoint: 'https://pve:8006'}\npools: [{id: a}]\n")
    return fake


def test_render_writes_a_private_file(pulumi: Pulumi) -> None:
    commands.INVENTORY.write_text("old")
    commands.INVENTORY.chmod(0o644)
    assert main(["render"]) == 0
    assert "pools" in commands.INVENTORY.read_text()
    assert stat.S_IMODE(commands.INVENTORY.stat().st_mode) == 0o600
    assert pulumi.calls == []


def test_ready_inventory_needs_no_template(pulumi: Pulumi) -> None:
    commands.TEMPLATE.rename(commands.INVENTORY)
    assert main(["preview"]) == 0
    assert pulumi.verbs == ["preview"]


def test_deploy(pulumi: Pulumi) -> None:
    assert main(["deploy", "--yes"]) == 0
    assert pulumi.verbs == ["refresh", "preview", "up"]


def test_broken_inventory_stops_before_pulumi(
    pulumi: Pulumi, capsys: pytest.CaptureFixture[str]
) -> None:
    commands.TEMPLATE.write_text("provider: {}")
    assert main(["deploy", "--yes"]) == 1
    assert pulumi.calls == []
    assert "provider.endpoint: не хватает обязательного поля" in capsys.readouterr().out


@pytest.mark.parametrize("command", ["deploy", "destroy"])
def test_no_terminal_and_no_yes(pulumi: Pulumi, command: str) -> None:
    assert main([command]) == 1
    assert pulumi.calls == []


def test_exit_code_of_pulumi_is_kept(pulumi: Pulumi) -> None:
    pulumi.fail = "refresh"
    assert main(["deploy", "--yes"]) == 255
    assert pulumi.verbs == ["refresh"]


def test_cancel_works_with_a_broken_inventory(pulumi: Pulumi) -> None:
    commands.TEMPLATE.write_text("{{")
    assert main(["cancel"]) == 0
    assert pulumi.verbs == ["cancel"]


def test_destroy_takes_dependents_along(pulumi: Pulumi) -> None:
    assert main(["destroy", "web", "--yes"]) == 0
    targets = [option for option in pulumi.calls[-1] if option.startswith("--target=")]
    assert targets == [f"--target={_urn('web')}", f"--target={_urn('ha-resource-web')}"]


@pytest.mark.parametrize(
    ("name", "message"), [("pool-prod", "Защищены от удаления: db"), ("nope", "Нет в стеке: nope")]
)
def test_destroy_refuses(
    pulumi: Pulumi, capsys: pytest.CaptureFixture[str], name: str, message: str
) -> None:
    assert main(["destroy", name, "--yes"]) == 1
    assert "destroy" not in pulumi.verbs
    assert message in capsys.readouterr().out


def test_destroy_all_shows_what_stays(pulumi: Pulumi, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["destroy", "--yes"]) == 0
    assert "--exclude-protected" in pulumi.calls[-1]
    stays, goes = capsys.readouterr().out.split("Будут удалены")
    assert "• db " in stays and "• pool-prod " in stays
    assert "• web " in goes and "• pool-test " in goes


def test_passthrough_leaves_options_to_pulumi(pulumi: Pulumi) -> None:
    assert main(["pulumi", "state", "unprotect", "--help"]) == 0
    assert pulumi.calls[-1] == ["state", "unprotect", "--help"]


def test_schema_describes_the_inventory(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["schema"]) == 0
    schema = json.loads(capsys.readouterr().out)
    assert {"vms", "containers", "provider"} <= schema["properties"].keys()


def test_replaced_copy_is_not_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    old = {"urn": _urn("a"), "type": "proxmoxve:x:X", "delete": True}
    state = json.dumps({"deployment": {"resources": [old]}})
    monkeypatch.setattr(engine, "_quiet", lambda *_args: state)
    assert engine.deployed() == []
