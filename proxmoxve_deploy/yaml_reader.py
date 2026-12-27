"""Reads YAML the way its author meant it.

PyYAML follows YAML 1.1, which has traps for an inventory: `21:30` and the MAC address
`52:54:00:22:01:50` are numbers in base 60, `0644` is octal, a date is not text, and the last of
two equal keys silently wins. Here only plain decimals are numbers, and a repeated key is an error.
"""

from __future__ import annotations

import re
from collections.abc import Hashable
from typing import Any

import yaml

from .errors import UserError


class _Loader(yaml.SafeLoader):
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        seen = set()
        for key_node, _value in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                continue
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, f"ключ {key!r} указан дважды", key_node.start_mark
                )
            seen.add(key)
        return super().construct_mapping(node, deep)


def _text(loader: _Loader, node: yaml.ScalarNode) -> str:
    return str(loader.construct_scalar(node))


def _integer(loader: _Loader, node: yaml.ScalarNode) -> int | str:
    text = _text(loader, node)
    return int(text) if re.fullmatch(r"[-+]?(0|[1-9][0-9]*)", text) else text


def _fraction(loader: _Loader, node: yaml.ScalarNode) -> float | str:
    text = _text(loader, node)
    return text if ":" in text or "_" in text else float(loader.construct_yaml_float(node))


_Loader.add_constructor("tag:yaml.org,2002:int", _integer)
_Loader.add_constructor("tag:yaml.org,2002:float", _fraction)
_Loader.add_constructor("tag:yaml.org,2002:timestamp", _text)


def read_yaml(text: str, name: str) -> Any:
    """The data in the text. `name` is the file to blame if it is broken."""
    try:
        return yaml.load(text, Loader=_Loader)
    except yaml.YAMLError as error:
        # Without the quoted line: it may hold a password.
        mark = getattr(error, "problem_mark", None)
        place = f"строка {mark.line + 1}, столбец {mark.column + 1}: " if mark else ""
        problem = getattr(error, "problem", None) or "файл не читается"
        raise UserError(f"{name}: ошибка YAML\n  {place}{problem}") from None
