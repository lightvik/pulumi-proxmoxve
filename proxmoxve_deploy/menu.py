"""Interactive menu, shown when the tool starts without a command."""

from __future__ import annotations

import questionary
from rich.markup import escape

from . import commands, engine
from .errors import UserError

_ACTIONS = [
    questionary.Choice("Deploy          (refresh → preview → up)", commands.deploy),
    questionary.Choice("Preview         (что изменится)", commands.preview),
    questionary.Choice("Render          (собрать и проверить inventory.yaml)", commands.render),
    questionary.Choice("Resources       (что есть в стеке)", commands.resources),
    questionary.Choice("Refresh         (обновить состояние из Proxmox)", commands.refresh),
    questionary.Choice("Destroy         (весь стек)", commands.destroy),
    questionary.Choice("Destroy target  (выбранные ресурсы)", commands.choose_and_destroy),
    questionary.Choice("Cancel          (снять блокировку стека)", commands.cancel),
    questionary.Choice("Exit", "exit"),
]


def run(title: str) -> None:
    commands.console.rule(f"[bold blue]{title}")
    while True:
        commands.console.print()
        action = questionary.select("Выберите действие:", choices=_ACTIONS).ask()
        if not callable(action):
            return
        try:
            action()
        except UserError as error:
            # The inventory can be fixed in another window, so stay in the menu.
            commands.console.print(f"\n[red]{escape(str(error))}[/red]")
        except engine.PulumiFailed as error:
            commands.console.print(f"\n[red]Pulumi завершился с кодом {error.code}[/red]")
