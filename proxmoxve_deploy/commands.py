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

_LOCKED = (
    "Стек занят: сейчас идёт другой запуск или прошлый был прерван. "
    "Если других запусков нет, выполните cancel"
)

console = Console(highlight=False)


def render() -> None:
    """Render the template and check the result."""
    if TEMPLATE.exists():
        _write_private(INVENTORY, render_template(TEMPLATE))
    count = len(plan(load_inventory(INVENTORY)))
    console.print(f"[green]✓[/green] {INVENTORY.name}: ресурсов — {count}")


def preview() -> None:
    render()
    _open_stack(create=True)
    if engine.is_locked():
        console.print(f"[yellow]{_LOCKED}[/yellow]")
    elif names := engine.interrupted():
        _explain_interrupted(names)
        console.print("[yellow]Когда проверите, выполните refresh --forget[/yellow]")
    _preview()


def deploy(yes: bool = False) -> None:
    _require_terminal(yes)
    render()
    _open_stack(create=True)
    _refresh(ask=not yes)
    _preview()
    if not yes and not _confirm("Применить изменения?"):
        return
    _rule("Deploy")
    engine.pulumi("up", "--yes", "--skip-preview", "--diff", inventory=INVENTORY)


def refresh(forget: bool = False) -> None:
    render()
    _open_stack()
    _refresh(ask=sys.stdin.isatty(), forget=forget)


def resources() -> None:
    """List what the stack holds, without asking Proxmox."""
    engine.select_stack()
    found = engine.deployed()
    if not found:
        console.print("[dim]Стек пуст.[/dim]")
        return
    width = max(len(resource.title) for resource in found)
    for resource in found:
        mark = "protect" if resource.protect else ""
        print(f"{resource.title:<{width}}  {mark}".rstrip())


def destroy(names: Sequence[str] = (), yes: bool = False, confirm: str | None = None) -> None:
    """Delete the given resources together with their dependents, or the whole stack."""
    if names:
        if confirm:
            raise UserError("--confirm — для удаления всего стека, с именами нужен --yes")
        _require_terminal(yes)
    ask = sys.stdin.isatty() and not yes and not confirm
    render()
    _open_stack()
    _refresh(ask)
    resources = engine.deployed()
    if names:
        _destroy_chosen(_find(names, resources), resources, ask)
    else:
        _destroy_all(resources, ask, confirm)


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


def return_files() -> None:
    """The container runs as root: give the state it wrote to the owner of the workspace."""
    directory = engine.state_directory()
    if directory and directory.is_relative_to(WORKSPACE) and directory.exists():
        for path in [directory, *directory.rglob("*")]:
            _give_to_owner(path)


def _open_stack(create: bool = False) -> None:
    engine.select_stack(create)
    if not engine.has_passphrase():
        console.print(
            "[yellow]PULUMI_CONFIG_PASSPHRASE не задана: пароли из pulumi-state/ прочитает любой, "
            "у кого есть этот каталог. Чтобы задать её, выполните команду "
            "pulumi stack change-secrets-provider passphrase и впишите ту же фразу в .env[/yellow]"
        )


def _refresh(ask: bool, forget: bool = False) -> None:
    if engine.is_locked():
        raise UserError(_LOCKED)
    options = []
    if names := engine.interrupted():
        _explain_interrupted(names)
        if not forget and not (ask and _confirm("Уже проверено, забыть о прерванном создании?")):
            raise UserError("Когда проверите, выполните refresh --forget")
        options.append("--clear-pending-creates")
    _rule("Refresh")
    engine.pulumi(
        "refresh", "--yes", "--skip-preview", "--run-program", *options, inventory=INVENTORY
    )


def _explain_interrupted(names: list[str]) -> None:
    lines = "\n".join(escape(f"• {name}") for name in names)
    console.print(
        Panel(
            f"{lines}\n\nПрошлый запуск оборвался, пока создавались эти ресурсы. Есть ли они "
            "в Proxmox, неизвестно. Проверьте и удалите то, что появилось: deploy создаст их "
            "заново, и существующие ему помешают.",
            title="[bold]Создание прервано[/bold]",
            border_style="yellow",
        )
    )


def _preview() -> None:
    _rule("Preview")
    engine.pulumi("preview", "--diff", inventory=INVENTORY)


def _find(names: Sequence[str], resources: list[engine.Deployed]) -> list[engine.Deployed]:
    if unknown := set(names) - {resource.name for resource in resources}:
        raise UserError(f"Нет в стеке: {', '.join(sorted(unknown))}")
    return [resource for resource in resources if resource.name in names]


def _destroy_chosen(
    chosen: list[engine.Deployed], resources: list[engine.Deployed], ask: bool
) -> None:
    doomed = engine.with_dependents(chosen, resources)
    if protected := [resource.name for resource in doomed if resource.protect]:
        raise UserError(
            f"Защищены от удаления: {', '.join(protected)}. "
            "Уберите protect: true и выполните deploy"
        )
    _show("Будут удалены", doomed)
    if not ask or _confirm("Удалить?"):
        _rule("Destroy")
        targets = [f"--target={resource.urn}" for resource in doomed]
        engine.pulumi("destroy", "--yes", "--skip-preview", *targets, inventory=INVENTORY)


def _destroy_all(resources: list[engine.Deployed], ask: bool, confirm: str | None) -> None:
    kept = engine.kept_by_protection(resources)
    doomed = [resource for resource in resources if resource not in kept]
    if kept:
        _show("Останутся: защищены (protect) или нужны защищённым", kept, "green")
    if not doomed:
        console.print("[dim]Удалять нечего.[/dim]")
        return
    _show("Будут удалены ВСЕ эти ресурсы", doomed)
    code = engine.code_of(doomed)
    if ask:
        answer = questionary.text("Введите yes, чтобы удалить:").ask()
        if answer != "yes":
            console.print("[yellow]Отменено.[/yellow]")
            return
    elif confirm != code:
        reason = (
            "Этот код не подходит: стек другой или изменился"
            if confirm
            else "Удаление всего стека без вопросов подтверждается кодом"
        )
        raise UserError(f"{reason}. Удалить всё, что в списке:\n  destroy --confirm {code}")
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
    _give_to_owner(path)


def _give_to_owner(path: Path) -> None:
    owner = WORKSPACE.stat()
    with contextlib.suppress(PermissionError):  # not root, or a filesystem without owners
        os.chown(path, owner.st_uid, owner.st_gid, follow_symlinks=False)
