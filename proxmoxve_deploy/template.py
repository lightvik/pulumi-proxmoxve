"""Renders inventory.yaml.j2 into inventory.yaml."""

from __future__ import annotations

import os
import traceback
from pathlib import Path
from typing import Any, NoReturn

import jinja2

from .errors import UserError
from .proxmox_api import TEMPLATE_FUNCTIONS
from .yaml_reader import read_yaml


class _Undefined(jinja2.Undefined):
    """A missing value may be tested or replaced with `default`, but not used.

    Standard Jinja2 prints it as nothing, and a forgotten variable becomes an empty password.
    """

    @property
    def _undefined_message(self) -> str:
        if self._undefined_obj is os.environ:
            return f"не задана переменная окружения {self._undefined_name}"
        return super()._undefined_message

    def _fail(self, *_args: Any) -> NoReturn:
        self._fail_with_undefined_error()

    __str__ = _fail
    __repr__ = _fail
    __iter__ = _fail
    __len__ = _fail


def _not_json(value: Any) -> NoReturn:
    str(value)  # an undefined value says here what is missing
    raise TypeError(f"tojson не умеет записывать {type(value).__name__}")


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
        return read_yaml(text, name)

    environment.policies["json.dumps_kwargs"] = {"sort_keys": True, "default": _not_json}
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
