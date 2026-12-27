"""Reads inventory.yaml and explains what is wrong with it."""

from __future__ import annotations

from collections.abc import Hashable
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from .errors import UserError
from .models import Inventory

_MESSAGES = {
    "missing": "не хватает обязательного поля",
    "extra_forbidden": "неизвестное поле",
    "string_type": "нужна строка; число или yes/no возьмите в кавычки",
    "int_type": "нужно целое число",
    "int_parsing": "нужно целое число",
    "bool_type": "нужно true или false",
    "bool_parsing": "нужно true или false",
    "list_type": "нужен список",
    "model_type": "нужен блок с полями",
    "dict_type": "нужен блок с полями",
}


class _UniqueKeyLoader(yaml.SafeLoader):
    """In plain YAML the last of two equal keys silently wins."""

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


def load_inventory(path: Path) -> Inventory:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise UserError(f"Нет файла {path.name}.j2 или {path.name} в {path.parent}") from None
    try:
        data = yaml.load(text, Loader=_UniqueKeyLoader)
    except yaml.YAMLError as error:
        raise UserError(f"{path.name}: ошибка YAML\n{_yaml_problem(error)}") from None
    if not isinstance(data, dict):
        raise UserError(f"{path.name}: файл пуст или это не набор разделов")
    try:
        return Inventory.model_validate(data)
    except ValidationError as error:
        problems = "\n".join(dict.fromkeys(_problems(error, data)))
        raise UserError(f"{path.name}: найдены ошибки\n{problems}") from None


def _yaml_problem(error: yaml.YAMLError) -> str:
    """The text and place of the problem, without the quoted line: it may hold a password."""
    mark = getattr(error, "problem_mark", None)
    place = f"строка {mark.line + 1}, столбец {mark.column + 1}: " if mark else ""
    return f"  {place}{getattr(error, 'problem', None) or 'файл не читается'}"


def _problems(error: ValidationError, data: Any) -> list[str]:
    problems = []
    for item in error.errors(include_url=False, include_input=False):
        kind = item["type"]
        if kind == "value_error":
            message = str(item["ctx"]["error"])
        else:
            message = _MESSAGES.get(kind, item["msg"])
        problems.append(f"  {_place(item['loc'], data, kind)}: {message}")
    return problems


def _place(location: tuple[int | str, ...], data: Any, kind: str) -> str:
    """`vms[0] (web).disks[1].size`. Steps that are not in the file, such as the name of a
    union member, are skipped."""
    place = ""
    for step in location:
        if isinstance(step, int) and isinstance(data, list):
            data = data[step]
            name = data.get("name") if isinstance(data, dict) else None
            place += f"[{step}]" + (f" ({name})" if name else "")
        elif isinstance(data, dict) and (
            step in data or (kind == "missing" and step == location[-1])
        ):
            data = data.get(step)
            place += f".{step}"
    return place.lstrip(".") or "весь файл"
