"""State compatibility with version 0.0.1.

Pulumi finds an existing resource by its type and name and compares its inputs. If any of them
changes, a deployed VM may be updated, or destroyed and created again. After a deliberate change
write the new registrations down:

    PYTHONPATH=. python tests/test_compat.py
"""

import json
from pathlib import Path

import pytest
from harness import run_program

COMPAT = Path(__file__).parent / "compat"
SNAPSHOT = COMPAT / "registered.json"
EXPECTED: dict[str, dict] = json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def registered() -> dict[str, dict]:
    with pytest.MonkeyPatch.context() as patch:
        resources = run_program(COMPAT / "inventory.yaml", patch)
    return {
        name: {"type": item.type, "inputs": item.inputs, "ignore_changes": item.ignore_changes}
        for name, item in resources.items()
    }


@pytest.fixture(scope="module")
def actual() -> dict[str, dict]:
    return registered()


def test_same_resources(actual: dict[str, dict]) -> None:
    assert sorted(actual) == sorted(EXPECTED)


@pytest.mark.parametrize("name", EXPECTED)
def test_resource(name: str, actual: dict[str, dict]) -> None:
    assert actual[name] == EXPECTED[name]


if __name__ == "__main__":
    text = json.dumps(registered(), ensure_ascii=False, indent=1, sort_keys=True)
    SNAPSHOT.write_text(f"{text}\n", encoding="utf-8")
