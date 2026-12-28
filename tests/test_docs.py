"""The documentation is executable: the reference and the examples must stay valid."""

from __future__ import annotations

import re
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from harness import ROOT, run_program

from proxmoxve_deploy.graph import plan
from proxmoxve_deploy.loader import load_inventory
from proxmoxve_deploy.models import Inventory, Spec
from proxmoxve_deploy.proxmox_api import TEMPLATE_FUNCTIONS
from proxmoxve_deploy.template import render

REFERENCE = ROOT / "docs" / "inventory.yaml.j2"
TEMPLATES = [
    REFERENCE,
    ROOT / "lab" / "inventory.yaml.j2",
    *ROOT.glob("examples/*/inventory.yaml.j2"),
]

SCHEMA = Inventory.model_json_schema()


def rendered(template: Path, workspace: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Render a template with made-up variables and files."""
    text = template.read_text(encoding="utf-8")
    for name in re.findall(r"env\.(\w+) \| default", text):
        monkeypatch.delenv(name, raising=False)
    for name in re.findall(r"env\.(\w+)(?! \| default)\b", text):
        monkeypatch.setenv(name, "https://192.0.2.10:8006" if "ENDPOINT" in name else "x")
    for name in re.findall(r"load_file\('([^']+)'\)", text):
        path = workspace / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("line 1\nline 2\n", encoding="utf-8")
    shutil.copy(template, workspace)
    result = workspace / "inventory.yaml"
    result.write_text(render(workspace / template.name), encoding="utf-8")
    return result


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda path: path.parent.name)
def test_template_is_valid(template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    inventory = rendered(template, tmp_path, monkeypatch)
    registered = run_program(inventory, monkeypatch)
    assert len(registered) == len(plan(load_inventory(inventory))) + 1  # and the provider


def test_free_text_is_secret(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Passwords are often written into these fields, so `preview` must not print them."""
    registered = run_program(rendered(REFERENCE, tmp_path, monkeypatch), monkeypatch).values()
    fields = {
        name: list(resource.inputs[name])
        for resource in registered
        for name in ("environmentVariables", "sourceRaw")
        if name in resource.inputs
    }
    assert fields == {"environmentVariables": ["$secret"], "sourceRaw": ["$secret"]}


def _properties(schema: dict[str, Any], value: Any) -> Iterator[tuple[str, Any]]:
    """Every (model name, data) the value consists of."""
    if "$ref" in schema:
        name = schema["$ref"].rpartition("/")[2]
        model = SCHEMA["$defs"][name]
        yield name, value
        yield from _nested(model, value)
    elif "discriminator" in schema:
        kind = value[schema["discriminator"]["propertyName"]]
        yield from _properties({"$ref": schema["discriminator"]["mapping"][kind]}, value)
    elif "anyOf" in schema:
        expected = {dict: ("object", None), list: ("array",)}.get(type(value), ())
        for option in schema["anyOf"]:
            if option.get("type") in expected:
                yield from _properties(option, value)
    elif isinstance(value, list):
        for item in value:
            yield from _properties(schema["items"], item)
    elif isinstance(value, dict) and isinstance(schema.get("additionalProperties"), dict):
        for item in value.values():
            yield from _properties(schema["additionalProperties"], item)


def _nested(model: dict[str, Any], value: Any) -> Iterator[tuple[str, Any]]:
    if isinstance(value, dict):
        for name, item in value.items():
            yield from _properties(model["properties"][name], item)


def _classes(base: type[Spec] = Spec) -> Iterator[type[Spec]]:
    for child in base.__subclasses__():
        yield child
        yield from _classes(child)


CLASSES = {spec.__name__: spec for spec in _classes()}


def _declared(model: str, field: str) -> tuple[str, str]:
    """A field that several models inherit needs one description, so name the class it is from."""
    owners = [
        c.__name__ for c in CLASSES[model].__mro__ if field in vars(c).get("__annotations__", {})
    ]
    return owners[-1], field


def test_reference_mentions_every_field(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = yaml.safe_load(rendered(REFERENCE, tmp_path, monkeypatch).read_text(encoding="utf-8"))
    used = {_declared("Inventory", name) for name in data}
    for model, value in _nested(SCHEMA, data):
        used |= {_declared(model, name) for name in value}

    models = {"Inventory": SCHEMA, **SCHEMA["$defs"]}
    fields = {
        _declared(model, name)
        for model, schema in models.items()
        for name, field in schema.get("properties", {}).items()
    }
    # Alternatives that exclude each other, and obsolete fields, are shown in comments.
    commented = set(re.findall(r"^\s*# (\w+): ", REFERENCE.read_text("utf-8"), re.MULTILINE))
    assert {(model, name) for model, name in fields - used if name not in commented} == set()


def test_every_template_function_is_described() -> None:
    text = (ROOT / "docs" / "jinja_functions.md").read_text(encoding="utf-8")

    def names(prefix: str, value: Any) -> Iterator[str]:
        if callable(value):
            yield prefix
        else:
            for name, item in vars(value).items():
                yield from names(f"{prefix}.{name}", item)

    functions = {full for name, item in TEMPLATE_FUNCTIONS.items() for full in names(name, item)}
    described = set(re.findall(r"`([\w.]+)[`(]", text))
    assert functions - described == set()
