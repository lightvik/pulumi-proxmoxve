"""Reads inventory.yaml and explains what is wrong with it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .errors import UserError
from .models import Inventory
from .yaml_reader import read_yaml

_MESSAGES = {
    "missing": "не хватает обязательного поля",
    "extra_forbidden": "неизвестное поле",
    "string_type": "нужна строка; число или yes/no возьмите в кавычки",
    "int_type": "нужно целое число",
    "int_parsing": "нужно целое число",
    "int_from_float": "нужно целое число",
    "float_type": "нужно число",
    "float_parsing": "нужно число",
    "bool_type": "нужно true или false",
    "bool_parsing": "нужно true или false",
    "list_type": "нужен список",
    "model_type": "нужен блок с полями",
    "dict_type": "нужен блок с полями",
    "literal_error": "допустимо {expected}",
    "union_tag_not_found": "не хватает обязательного поля type",
    "union_tag_invalid": "неизвестный type, допустимы: {expected_tags}",
}


def load_inventory(path: Path) -> Inventory:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise UserError(f"Нет файла {path.name}.j2 или {path.name} в {path.parent}") from None
    data = read_yaml(text, path.name)
    if not isinstance(data, dict):
        raise UserError(f"{path.name}: файл пуст или это не набор разделов")
    try:
        return Inventory.model_validate(data)
    except ValidationError as error:
        problems = "\n".join(_problems(error, data))
        raise UserError(f"{path.name}: найдены ошибки\n{problems}") from None


def _problems(error: ValidationError, data: Any) -> list[str]:
    """One line for every place. A field of several types reports what each of them expects."""
    places: dict[str, dict[str, None]] = {}
    for item in error.errors(include_url=False, include_input=False):
        kind, context = item["type"], item.get("ctx", {})
        if kind == "value_error":
            message = str(context["error"])
        else:
            message = _MESSAGES.get(kind, item["msg"]).format_map(context)
        places.setdefault(_place(item["loc"], data, kind), {})[message] = None
    return [
        f"  {place}: {', или '.join(messages)}"
        for place, messages in places.items()
        # A mistake inside a block says more than what could stand instead of the block.
        if not any(other.startswith(f"{place}.") for other in places)
    ]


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
