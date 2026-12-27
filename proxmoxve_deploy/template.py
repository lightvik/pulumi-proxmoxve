"""Renders inventory.yaml.j2 into inventory.yaml."""

from __future__ import annotations

import os
import traceback
from pathlib import Path
from typing import Any, NoReturn

import jinja2
import yaml

from .errors import UserError
from .proxmox_api import TEMPLATE_FUNCTIONS


class _Undefined(jinja2.Undefined):
    """A missing value may be tested or replaced with `default`, but not used.

    Standard Jinja2 prints it as nothing, and a forgotten variable becomes an empty password.
    """

    def _fail(self, *_args: Any) -> NoReturn:
        if self._undefined_obj is os.environ:
            raise jinja2.UndefinedError(f"не задана переменная окружения {self._undefined_name}")
        self._fail_with_undefined_error()

    __str__ = _fail
    __iter__ = _fail
    __len__ = _fail


def render(template: Path) -> str:
    """Render the template. Other files are looked up relative to its directory."""
    directory = template.parent

    def source(name: str) -> tuple[str, str, None]:
        path = directory / name
        try:
            return path.read_text(encoding="utf-8"), str(path), None
        except OSError as error:
            raise UserError(f"{name}: {error.strerror}") from None

    environment = jinja2.Environment(
        loader=jinja2.FunctionLoader(source), undefined=_Undefined, keep_trailing_newline=True
    )

    def load_yaml(name: str) -> Any:
        rendered = name.endswith(".j2")
        text = environment.get_template(name).render() if rendered else source(name)[0]
        try:
            return yaml.safe_load(text)
        except yaml.YAMLError as error:
            mark = getattr(error, "problem_mark", None)
            place = f", строка {mark.line + 1}" if mark else ""
            raise UserError(f"{name}{place}: ошибка YAML") from None

    environment.globals.update(TEMPLATE_FUNCTIONS)
    environment.globals.update(
        env=os.environ, load_yaml=load_yaml, load_file=lambda name: source(name)[0]
    )
    try:
        return environment.get_template(template.name).render()
    except jinja2.TemplateSyntaxError as error:
        raise UserError(f"{_short(error.filename, template)}:{error.lineno}: {error}") from None
    except UserError:
        raise
    except Exception as error:  # whatever an expression in the template may raise
        raise UserError(f"{_place(error, template)}: {error}") from error


def _place(error: Exception, template: Path) -> str:
    """File and line of the innermost template frame: Jinja2 puts them into the traceback."""
    place = template.name
    for frame in traceback.extract_tb(error.__traceback__):
        if frame.filename.startswith(str(template.parent)) and not frame.filename.endswith(".py"):
            place = f"{_short(frame.filename, template)}:{frame.lineno}"
    return place


def _short(filename: str | None, template: Path) -> str:
    return str(filename or template).removeprefix(f"{template.parent}/")
