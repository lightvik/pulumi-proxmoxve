"""State compatibility with version 0.0.1.

Pulumi finds an existing resource by its type and name and compares its inputs. If any of them
changes, a deployed VM may be updated, or destroyed and created again. After a deliberate change
write the new registrations down:

    PYTHONPATH=. python tests/test_compat.py
"""

import json
from pathlib import Path

import pytest
from harness import Registered, run_program

from proxmoxve_deploy.renames import old_names

COMPAT = Path(__file__).parent / "compat"
SNAPSHOT = COMPAT / "registered.json"
EXPECTED: dict[str, dict] = json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def registered() -> dict[str, dict]:
    """What Pulumi compares with the state of 0.0.1, under the names it finds there."""
    state = [{"urn": f"urn::{name}", **item} for name, item in EXPECTED.items()]
    with pytest.MonkeyPatch.context() as patch:
        resources = run_program(COMPAT / "inventory.yaml", patch, old_names(state))
    return {
        _name_in_state(name, item): {
            "type": item.type,
            "inputs": item.inputs,
            "ignore_changes": item.ignore_changes,
        }
        for name, item in resources.items()
    }


def _name_in_state(name: str, item: Registered) -> str:
    return next((old for old in item.old_names if old in EXPECTED), name)


@pytest.fixture(scope="module")
def actual() -> dict[str, dict]:
    return registered()


def test_same_resources(actual: dict[str, dict]) -> None:
    assert sorted(actual) == sorted(EXPECTED)


IPSET = {"type": "proxmoxve:firewall/ipsetLegacy:IpsetLegacy"}


def test_old_name_goes_to_the_guest_that_had_it() -> None:
    state = [
        {**IPSET, "urn": "urn::fw-ipset-office", "inputs": {"name": "office"}},
        {
            **IPSET,
            "urn": "urn::fw-ipset-ipfilter-net0",
            "inputs": {"name": "ipfilter-net0", "vmId": 7},
        },
        {
            **IPSET,
            "urn": "urn::fw-ipset-8-ipfilter-net0",
            "inputs": {"name": "ipfilter-net0", "vmId": 8},
        },
        {"type": "proxmoxve:index/vmLegacy:VmLegacy", "urn": "urn::web", "inputs": {"vmId": 7}},
    ]
    assert old_names(state) == {"fw-ipset-7-ipfilter-net0": "fw-ipset-ipfilter-net0"}


@pytest.mark.parametrize("name", EXPECTED)
def test_resource(name: str, actual: dict[str, dict]) -> None:
    assert actual[name] == EXPECTED[name]


if __name__ == "__main__":
    text = json.dumps(registered(), ensure_ascii=False, indent=1, sort_keys=True)
    SNAPSHOT.write_text(f"{text}\n", encoding="utf-8")
