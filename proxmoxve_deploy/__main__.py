"""Command line of the tool."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import version

from rich.markup import escape

from . import __version__, commands, engine, menu
from .errors import UserError


def full_version() -> str:
    """The same string as the image tag: Pulumi, provider, tool."""
    return f"{version('pulumi')}-{version('pulumi-proxmoxve')}-v{__version__}"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pulumi-proxmoxve",
        description="Развёртывание ресурсов Proxmox VE по inventory.yaml. "
        "Без команды открывается меню.",
    )
    parser.add_argument("--version", action="version", version=full_version())
    actions = parser.add_subparsers(dest="command", metavar="команда")

    actions.add_parser("render", help="собрать inventory.yaml из шаблона и проверить")
    actions.add_parser("preview", help="показать, что изменится")
    deploy = actions.add_parser("deploy", help="обновить состояние, показать изменения, применить")
    refresh = actions.add_parser("refresh", help="обновить состояние из Proxmox")
    refresh.add_argument(
        "--forget", action="store_true", help="забыть о создании, которое оборвал прошлый запуск"
    )
    actions.add_parser("resources", help="показать ресурсы стека и какие из них защищены")
    destroy = actions.add_parser("destroy", help="удалить весь стек или указанные ресурсы")
    destroy.add_argument("names", nargs="*", metavar="имя", help="имя ресурса из resources")
    destroy.add_argument(
        "--confirm", metavar="код", help="удалить весь стек; код покажет destroy --yes"
    )
    for action in (deploy, destroy):
        action.add_argument("--yes", "-y", action="store_true", help="не спрашивать подтверждение")
    actions.add_parser("cancel", help="снять блокировку после прерванного запуска")
    actions.add_parser("schema", help="вывести JSON Schema для inventory.yaml")
    # Everything after `pulumi` belongs to Pulumi, including options such as --help.
    actions.add_parser("pulumi", help="выполнить любую команду Pulumi", add_help=False)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if argv[:1] == ["pulumi"]:
            commands.passthrough(argv[1:])
            return 0
        arguments = vars(_parser().parse_args(argv))
        command = arguments.pop("command")
        if command:
            getattr(commands, command)(**arguments)
        elif sys.stdin.isatty():
            menu.run(f"pulumi-proxmoxve {full_version()}")
        else:
            _parser().print_help()
            return 2
    except UserError as error:
        commands.console.print(f"[red]{escape(str(error))}[/red]")
        return 1
    except engine.PulumiFailed as error:
        return error.code
    except KeyboardInterrupt:
        commands.console.print("\n[yellow]Прервано.[/yellow]")
        return 130
    finally:
        commands.return_files()
    return 0


if __name__ == "__main__":
    sys.exit(main())
