"""What the tool can do, for the command line and for the menu."""

from __future__ import annotations

import contextlib
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

import questionary
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from . import engine
from .errors import UserError
from .graph import plan
from .loader import load_inventory
from .models import Inventory
from .template import render as render_template

WORKSPACE = Path(os.environ.get("WORKSPACE", "/workspace"))
INVENTORY = WORKSPACE / "inventory.yaml"
TEMPLATE = WORKSPACE / "inventory.yaml.j2"

console = Console(highlight=False)


def render() -> None:
    """Render the template and check the result."""
    if TEMPLATE.exists():
        _write_private(INVENTORY, render_template(TEMPLATE))
    count = len(plan(load_inventory(INVENTORY)))
    console.print(f"[green]✓[/green] {INVENTORY.name}: ресурсов — {count}")


def preview() -> None:
    render()
    engine.select_stack()
    _preview()


def deploy(yes: bool = False) -> None:
    _require_terminal(yes)
    render()
    engine.select_stack()
    _refresh()
    _preview()
    if not yes and not _confirm("Применить изменения?"):
        return
    _rule("Deploy")
    engine.pulumi("up", "--yes", "--skip-preview", "--diff", inventory=INVENTORY)


def refresh() -> None:
    render()
    engine.select_stack()
    _refresh()


def destroy(names: Sequence[str] = (), yes: bool = False) -> None:
    """Delete the given resources together with their dependents, or the whole stack."""
    _require_terminal(yes)
    render()
    engine.select_stack()
    _refresh()
    resources = engine.deployed()
    if names:
        _destroy_chosen(_find(names, resources), resources, yes)
    else:
        _destroy_all(resources, yes)


def cancel() -> None:
    """Release the lock left by an interrupted run."""
    engine.select_stack()
    engine.pulumi("cancel", "--yes")


def schema() -> None:
    """Print the JSON Schema of the inventory, for editors and other tools."""
    print(json.dumps(Inventory.model_json_schema(), ensure_ascii=False, indent=2))


def passthrough(args: Sequence[str]) -> None:
    """Run any Pulumi command on the stack."""
    engine.select_stack()
    engine.pulumi(*args, inventory=INVENTORY)


def choose_and_destroy() -> None:
    engine.select_stack()
    choices = [
        questionary.Choice(resource.title, value=resource.name) for resource in engine.deployed()
    ]
    if not choices:
        console.print("[dim]Стек пуст.[/dim]")
        return
    names = questionary.checkbox("Что удалить (пробел — отметить):", choices=choices).ask()
    if names:
        destroy(names)


def _refresh() -> None:
    _rule("Refresh")
    engine.pulumi("refresh", "--yes", "--skip-preview", "--run-program", inventory=INVENTORY)


def _preview() -> None:
    _rule("Preview")
    engine.pulumi("preview", "--diff", inventory=INVENTORY)


def _find(names: Sequence[str], resources: list[engine.Deployed]) -> list[engine.Deployed]:
    if unknown := set(names) - {resource.name for resource in resources}:
        raise UserError(f"Нет в стеке: {', '.join(sorted(unknown))}")
    return [resource for resource in resources if resource.name in names]


def _destroy_chosen(
    chosen: list[engine.Deployed], resources: list[engine.Deployed], yes: bool
) -> None:
    doomed = engine.with_dependents(chosen, resources)
    if protected := [resource.name for resource in doomed if resource.protect]:
        raise UserError(
            f"Защищены от удаления: {', '.join(protected)}. "
            "Уберите protect: true и выполните deploy"
        )
    _show("Будут удалены", doomed)
    if yes or _confirm("Удалить?"):
        _rule("Destroy")
        targets = [f"--target={resource.urn}" for resource in doomed]
        engine.pulumi("destroy", "--yes", "--skip-preview", *targets, inventory=INVENTORY)


def _destroy_all(resources: list[engine.Deployed], yes: bool) -> None:
    kept = engine.kept_by_protection(resources)
    doomed = [resource for resource in resources if resource not in kept]
    if kept:
        _show("Останутся: защищены (protect) или нужны защищённым", kept, "green")
    if not doomed:
        console.print("[dim]Удалять нечего.[/dim]")
        return
    _show("Будут удалены ВСЕ эти ресурсы", doomed)
    if not yes:
        answer = questionary.text("Введите yes, чтобы удалить:").ask()
        if answer != "yes":
            console.print("[yellow]Отменено.[/yellow]")
            return
    _rule("Destroy")
    engine.pulumi("destroy", "--yes", "--skip-preview", "--exclude-protected", inventory=INVENTORY)


def _show(title: str, resources: list[engine.Deployed], color: str = "red") -> None:
    lines = "\n".join(escape(f"• {resource.title}") for resource in resources)
    console.print(Panel(lines, title=f"[bold]{title}[/bold]", border_style=color))


def _rule(title: str) -> None:
    console.print()
    console.rule(f"[bold blue]{title}")


def _confirm(question: str) -> bool:
    if questionary.confirm(question, default=False).ask():
        return True
    console.print("[yellow]Отменено.[/yellow]")
    return False


def _require_terminal(yes: bool) -> None:
    """Fail before doing anything rather than at the question."""
    if not yes and not sys.stdin.isatty():
        raise UserError("Нет терминала для подтверждения: добавьте --yes или docker run -it")


def _write_private(path: Path, text: str) -> None:
    """The result holds passwords: only the owner of the workspace may read it."""
    path.touch(mode=0o600)
    path.chmod(0o600)
    path.write_text(text, encoding="utf-8")
    owner = path.parent.stat()
    with contextlib.suppress(PermissionError):  # not root, or a filesystem without owners
        os.chown(path, owner.st_uid, owner.st_gid)
