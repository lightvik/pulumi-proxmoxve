"""State compatibility with 3.246.0-8.2.1-v0.0.47, the last version before the rework.

Pulumi finds an existing resource by its type and name and compares its inputs. If any of them
changes, a deployed VM may be updated, or destroyed and created again.
"""

import json
from pathlib import Path

import pytest
from harness import Registered, run_program

COMPAT = Path(__file__).parent / "compat"
SNAPSHOT: dict[str, dict] = json.loads((COMPAT / "state.json").read_text(encoding="utf-8"))

# Named after the content of the SDN section now. Making one again only applies the same SDN.
APPLIER = "sdn-applier"

# The clone used to get a name made up by Proxmox instead of the one in the inventory.
NOW_NAMED = {"app01", "keep-clone"}


def _comparable(value: object, key: str = "") -> object:
    """Drop differences that do not touch the resource: secret marks, form of tags, `""`."""
    if isinstance(value, dict):
        if value.keys() == {"$secret"}:
            return _comparable(value["$secret"])
        return {key: _comparable(item, key) for key, item in value.items() if item != ""}
    if isinstance(value, list):
        items = [_comparable(item) for item in value]
        return sorted(str(item).lower() for item in items) if key == "tags" else items
    return value.rstrip("\n") if key == "description" and isinstance(value, str) else value


@pytest.fixture(scope="module")
def registered() -> dict[str, Registered]:
    with pytest.MonkeyPatch.context() as patch:
        return run_program(COMPAT / "inventory.yaml", patch)


def test_same_resources(registered: dict[str, Registered]) -> None:
    names = {name for name in registered if not name.startswith((APPLIER, "sdn-finalizer"))}
    assert sorted(names) == sorted(SNAPSHOT.keys() - {APPLIER})


@pytest.mark.parametrize("name", sorted(SNAPSHOT.keys() - {APPLIER}))
def test_resource(name: str, registered: dict[str, Registered]) -> None:
    old, new = SNAPSHOT[name], registered[name]
    assert old["type"] in (new.type, *new.aliases)
    assert sorted(new.ignore_changes) == old["ignore_changes"]
    if name in NOW_NAMED:
        assert new.inputs.pop("name") == name
    assert _comparable(new.inputs) == _comparable(old["inputs"])
