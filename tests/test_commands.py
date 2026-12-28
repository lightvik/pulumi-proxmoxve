from __future__ import annotations

import json
import os
import signal
import stat
import subprocess
import sys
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

    def __init__(self, state: Path) -> None:
        self.state = state
        self.state.mkdir()
        self.calls: list[list[str]] = []
        self.fail: str | None = None
        self.has_stack = True
        self.creating: list[str] = []
        self.environment: dict[str, str] = {}

    def Popen(self, command: list[str], **options: Any) -> Any:  # noqa: N802 (stands in for it)
        self.environment = options["env"] or {}
        code = self(command).returncode
        return type("Process", (), {"wait": lambda _self: code})()

    def __call__(self, command: list[str], **_options: Any) -> subprocess.CompletedProcess[str]:
        assert command[0] == "pulumi"
        self.calls.append(command[1:])
        if command[1:3] == ["stack", "select"] and not self.has_stack:
            error = "error: no stack named 'stack' found"
            return subprocess.CompletedProcess(command, 6, stdout="", stderr=error)
        resources = [{"urn": _urn("proxmox"), "type": "pulumi:providers:proxmoxve"}] + [
            {
                "urn": _urn(name),
                "type": "proxmoxve:x:X",
                "protect": protect,
                "created": f"2026-12-27T00:00:00Z {name}",
                "dependencies": [_urn(item) for item in depends_on],
            }
            for name, (depends_on, protect) in STATE.items()
        ]
        pending = [{"type": "creating", "resource": {"urn": _urn(name)}} for name in self.creating]
        output = json.dumps({"deployment": {"resources": resources, "pending_operations": pending}})
        code = 255 if command[1] == self.fail else 0
        return subprocess.CompletedProcess(command, code, stdout=output, stderr="")

    @property
    def verbs(self) -> list[str]:
        return [call[0] for call in self.calls if call[0] != "stack"]


@pytest.fixture
def pulumi(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Pulumi:
    fake = Pulumi(tmp_path / "pulumi-state")
    monkeypatch.setattr(subprocess, "run", fake)
    monkeypatch.setattr(subprocess, "Popen", fake.Popen)
    monkeypatch.setenv("PULUMI_CONFIG_PASSPHRASE", "phrase")
    monkeypatch.setattr(commands, "WORKSPACE", tmp_path)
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


@pytest.mark.parametrize("command", [["deploy"], ["destroy", "web"]])
def test_no_terminal_and_no_yes(pulumi: Pulumi, command: list[str]) -> None:
    assert main(command) == 1
    assert pulumi.calls == []


def test_new_stack_needs_a_passphrase(
    pulumi: Pulumi, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pulumi.has_stack = False
    monkeypatch.setenv("PULUMI_CONFIG_PASSPHRASE", "")
    assert main(["deploy", "--yes"]) == 1
    assert pulumi.calls == [["stack", "select", "stack"]]
    assert "Задайте PULUMI_CONFIG_PASSPHRASE" in capsys.readouterr().out

    monkeypatch.setenv("PULUMI_CONFIG_PASSPHRASE", "phrase")
    pulumi.state.rmdir()
    assert main(["deploy", "--yes"]) == 0
    assert ["stack", "init", "stack"] in pulumi.calls
    assert pulumi.state.exists()


@pytest.mark.parametrize(
    "command",
    [["resources"], ["cancel"], ["refresh"], ["destroy", "--yes"], ["pulumi", "stack", "output"]],
)
@pytest.mark.parametrize("directory", [True, False])
def test_no_stack_is_created_by_accident(
    pulumi: Pulumi, capsys: pytest.CaptureFixture[str], command: list[str], directory: bool
) -> None:
    pulumi.has_stack = False
    if not directory:
        pulumi.state.rmdir()
    assert main(command) == 1
    assert pulumi.calls == ([["stack", "select", "stack"]] if directory else [])
    assert pulumi.state.exists() == directory
    assert "его создаёт deploy" in capsys.readouterr().out


def test_unreadable_state_is_not_a_missing_one(
    pulumi: Pulumi, capsys: pytest.CaptureFixture[str]
) -> None:
    pulumi.fail = "stack"
    assert main(["deploy", "--yes"]) == 1
    assert pulumi.calls == [["stack", "select", "stack"]]
    assert "Состояние не открывается" in capsys.readouterr().out


def test_passphrase_from_a_file(
    pulumi: Pulumi, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(pulumi.state.parent)
    monkeypatch.setenv("PULUMI_CONFIG_PASSPHRASE", "")
    monkeypatch.setenv("PULUMI_CONFIG_PASSPHRASE_FILE", "phrase")
    pulumi.has_stack = False

    assert main(["preview"]) == 1
    assert "не прочитать" in capsys.readouterr().out
    file = pulumi.state.parent / "phrase"
    file.write_text("\n")
    assert main(["preview"]) == 1
    assert "пуст" in capsys.readouterr().out
    assert pulumi.calls == []

    file.write_text("secret\n")
    assert main(["preview"]) == 0
    assert ["stack", "init", "stack"] in pulumi.calls
    assert "PULUMI_CONFIG_PASSPHRASE" not in pulumi.environment
    assert pulumi.environment["PULUMI_CONFIG_PASSPHRASE_FILE"] == str(file)
    output = capsys.readouterr().out
    assert "не задана" not in output and "secret" not in output


def test_passphrase_wins_over_the_file(pulumi: Pulumi, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PULUMI_CONFIG_PASSPHRASE_FILE", "/nowhere")
    assert main(["preview"]) == 0
    assert pulumi.environment["PULUMI_CONFIG_PASSPHRASE"] == "phrase"


def test_existing_stack_opens_with_an_empty_passphrase(
    pulumi: Pulumi, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PULUMI_CONFIG_PASSPHRASE", "")
    assert main(["preview"]) == 0
    assert "PULUMI_CONFIG_PASSPHRASE не задана" in capsys.readouterr().out


@pytest.mark.parametrize("command", [["deploy", "--yes"], ["refresh"], ["destroy", "web", "--yes"]])
def test_interrupted_creation_stops_the_run(
    pulumi: Pulumi, capsys: pytest.CaptureFixture[str], command: list[str]
) -> None:
    pulumi.creating = ["vm1"]
    assert main(command) == 1
    assert pulumi.verbs == []
    output = capsys.readouterr().out
    assert "• vm1" in output and "refresh --forget" in output


def test_forget_interrupted_creation(pulumi: Pulumi) -> None:
    assert main(["refresh", "--forget"]) == 0
    assert "--clear-pending-creates" not in pulumi.calls[-1]
    pulumi.creating = ["vm1"]
    assert main(["refresh", "--forget"]) == 0
    assert "--clear-pending-creates" in pulumi.calls[-1]


def test_forget_after_a_question(pulumi: Pulumi, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", type("Terminal", (), {"isatty": lambda _self: True})())
    monkeypatch.setattr(commands, "_confirm", lambda _question: agreed)
    pulumi.creating = ["vm1"]
    agreed = False
    assert main(["refresh"]) == 1
    assert pulumi.verbs == []
    agreed = True
    assert main(["refresh"]) == 0
    assert "--clear-pending-creates" in pulumi.calls[-1]


def test_locked_stack(pulumi: Pulumi, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A run in progress also has creations without a result: they must not be forgotten."""
    lock = tmp_path / "pulumi-state/.pulumi/locks/organization/proxmoxve-project/stack/1.json"
    lock.parent.mkdir(parents=True)
    lock.touch()
    pulumi.creating = ["vm1"]
    assert main(["refresh", "--forget"]) == 1
    assert pulumi.verbs == []
    assert "Стек занят" in capsys.readouterr().out
    assert main(["preview"]) == 0
    output = capsys.readouterr().out
    assert "Стек занят" in output and "Создание прервано" not in output


def test_preview_warns_about_an_interrupted_creation(
    pulumi: Pulumi, capsys: pytest.CaptureFixture[str]
) -> None:
    pulumi.creating = ["vm1"]
    assert main(["preview"]) == 0
    assert pulumi.verbs == ["preview"]
    output = capsys.readouterr().out
    assert "• vm1" in output and "refresh --forget" in output


def test_program_learns_old_names(pulumi: Pulumi, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine, "old_names", lambda _state: {"new": "old"})
    assert main(["pulumi", "up"]) == 0
    assert json.loads(pulumi.environment["OLD_NAMES"]) == {"new": "old"}


def test_state_goes_to_the_owner_of_the_workspace(
    pulumi: Pulumi, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "pulumi-state/.pulumi").mkdir(parents=True)
    (tmp_path / "pulumi-state/link").symlink_to("/etc/passwd")
    given: dict[Path, bool] = {}
    monkeypatch.setattr(
        os, "chown", lambda path, *_owner, follow_symlinks: given.update({path: follow_symlinks})
    )
    pulumi.fail = "preview"
    assert main(["preview"]) == 255
    state = tmp_path / "pulumi-state"
    assert given.keys() == {commands.INVENTORY, state, state / ".pulumi", state / "link"}
    assert not any(given.values())


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM])
def test_interrupt_lets_pulumi_finish(tmp_path: Path, number: signal.Signals) -> None:
    fake = tmp_path / "pulumi"
    fake.write_text(
        "#!/bin/sh\n"
        "[ $1 = stack ] && echo {} && exit\n"
        "trap 'sleep 1; echo finished; exit 7' INT\n"
        "echo ready\n"
        "while :; do sleep 0.1; done\n"
    )
    fake.chmod(0o755)
    run = "import sys; from proxmoxve_deploy.__main__ import main; sys.exit(main(['pulumi', 'up']))"
    process = subprocess.Popen(
        [sys.executable, "-c", run],
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "PYTHONPATH": str(Path(commands.__file__).parent.parent),
        },
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert process.stdout
    assert process.stdout.readline() == "ready\n"
    process.send_signal(number)
    assert process.communicate(timeout=10)[0] == "finished\n"
    assert process.returncode == 7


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


def _code(pulumi: Pulumi, capsys: pytest.CaptureFixture[str], *options: str) -> str:
    """The code that a refused destroy of the whole stack asks for."""
    assert main(["destroy", *options]) == 1
    assert "destroy" not in pulumi.verbs
    return capsys.readouterr().out.rpartition("--confirm ")[2].strip()


def test_destroy_all_shows_what_stays(pulumi: Pulumi, capsys: pytest.CaptureFixture[str]) -> None:
    code = _code(pulumi, capsys)
    assert main(["destroy", "--confirm", code]) == 0
    assert "--exclude-protected" in pulumi.calls[-1]
    stays, goes = capsys.readouterr().out.split("Будут удалены")
    assert "• db " in stays and "• pool-prod " in stays
    assert "• web " in goes and "• pool-test " in goes


def test_destroy_all_needs_the_code_of_this_list(
    pulumi: Pulumi, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    code = _code(pulumi, capsys, "--yes")
    assert _code(pulumi, capsys, "--confirm", "00000000") == code
    monkeypatch.setitem(STATE, "db", (("pool-prod",), False))  # would be deleted as well now
    assert _code(pulumi, capsys, "--confirm", code) != code


def test_code_is_not_for_chosen_resources(pulumi: Pulumi) -> None:
    assert main(["destroy", "web", "--confirm", "00000000"]) == 1
    assert pulumi.calls == []


def test_resources(pulumi: Pulumi, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["resources"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line.split() for line in lines[2:4]] == [["db", "[X]", "protect"], ["web", "[X]"]]
    assert pulumi.verbs == []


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
