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


def _without_secret_marks(value: object) -> object:
    """Marking a value as a secret changes how the state is stored, not the resource."""
    if isinstance(value, dict):
        if value.keys() == {"$secret"}:
            return _without_secret_marks(value["$secret"])
        return {key: _without_secret_marks(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_without_secret_marks(item) for item in value]
    return value


@pytest.fixture(scope="module")
def registered() -> dict[str, Registered]:
    with pytest.MonkeyPatch.context() as patch:
        return run_program(COMPAT / "inventory.yaml", patch)


def test_same_resources(registered: dict[str, Registered]) -> None:
    assert sorted(registered) == sorted(SNAPSHOT)


@pytest.mark.parametrize("name", sorted(SNAPSHOT))
def test_resource(name: str, registered: dict[str, Registered]) -> None:
    old, new = SNAPSHOT[name], registered[name]
    assert new.type == old["type"]
    assert _without_secret_marks(new.inputs) == _without_secret_marks(old["inputs"])
    assert sorted(new.ignore_changes) == old["ignore_changes"]
