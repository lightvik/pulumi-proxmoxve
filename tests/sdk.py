"""Signatures of the pulumi-proxmoxve classes, read from the source without importing it."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from functools import cache
from importlib.util import find_spec
from pathlib import Path

_SPEC = find_spec("pulumi_proxmoxve")
assert _SPEC and _SPEC.origin
ROOT = Path(_SPEC.origin).parent


@dataclass(frozen=True)
class Argument:
    kind: str
    """`str`, `int`, `list[str]`, `dict[str, int]` or the name of an Args class."""

    required: bool


@cache
def _module(path: Path) -> dict[str, ast.ClassDef]:
    body = ast.parse(path.read_text(encoding="utf-8")).body
    return {node.name: node for node in body if isinstance(node, ast.ClassDef)}


@cache
def find(path: str) -> tuple[Path, str]:
    """Directory and class name for a path such as `sdn.zone.Simple`."""
    *packages, name = path.split(".")
    directory = ROOT.joinpath(*packages)
    for module in directory.glob("*.py"):
        if module.name not in ("_inputs.py", "outputs.py") and f"{name}Args" in _module(module):
            return directory, name
    raise LookupError(path)


def resources() -> set[str]:
    """Every resource class, for example `sdn.zone.Simple`."""
    return {
        ".".join((*path.parent.relative_to(ROOT).parts, name))
        for path in ROOT.rglob("*.py")
        for name, node in _module(path).items()
        if "CustomResource" in {ast.unparse(base).rpartition(".")[2] for base in node.bases}
    }


@cache
def arguments(directory: Path, class_name: str) -> dict[str, Argument]:
    for module in directory.glob("*.py"):
        if module.name != "outputs.py" and class_name in _module(module):
            node = _module(module)[class_name]
            break
    else:
        raise LookupError(f"{directory}: {class_name}")
    init = next(i for i in node.body if isinstance(i, ast.FunctionDef) and i.name == "__init__")
    names = init.args.args[1:] + init.args.kwonlyargs  # without `__self__`
    defaults: list[ast.expr | None] = [
        *([None] * (len(init.args.args) - 1 - len(init.args.defaults))),
        *init.args.defaults,
        *init.args.kw_defaults,
    ]
    return {
        arg.arg: Argument(_kind(arg.annotation), required=default is None)
        for arg, default in zip(names, defaults, strict=True)
    }


def _kind(node: ast.expr | None) -> str:
    match node:
        case ast.Constant(value=str(text)):
            return _kind(ast.parse(text, mode="eval").body)
        case ast.Subscript(value=wrapper, slice=inner):
            name = ast.unparse(wrapper).rpartition(".")[2]
            if name == "Sequence":
                return f"list[{_kind(inner)}]"
            if name == "Mapping":
                assert isinstance(inner, ast.Tuple)
                return f"dict[{_kind(inner.elts[0])}, {_kind(inner.elts[1])}]"
            if name == "Union":
                assert isinstance(inner, ast.Tuple)
                return _kind(inner.elts[0])
            return _kind(inner)
        case ast.Name() | ast.Attribute():
            return ast.unparse(node).rpartition(".")[2]
    raise ValueError(ast.dump(node) if node else "no annotation")
