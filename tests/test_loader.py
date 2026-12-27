from __future__ import annotations

from pathlib import Path

import pytest

from proxmoxve_deploy.errors import UserError
from proxmoxve_deploy.loader import load_inventory

PROVIDER = "provider: {endpoint: 'https://pve:8006', api_token: hunter2}\n"


def problems(tmp_path: Path, text: str) -> str:
    path = tmp_path / "inventory.yaml"
    path.write_text(PROVIDER + text, encoding="utf-8")
    with pytest.raises(UserError) as caught:
        load_inventory(path)
    message = str(caught.value)
    assert "hunter2" not in message
    return message


def test_minimal(tmp_path: Path) -> None:
    path = tmp_path / "inventory.yaml"
    path.write_text(PROVIDER + "vms:\npools: [{id: prod}]\n", encoding="utf-8")
    inventory = load_inventory(path)
    assert (inventory.vms, [pool.id for pool in inventory.pools]) == ([], ["prod"])


def test_no_file(tmp_path: Path) -> None:
    with pytest.raises(UserError, match=r"Нет файла inventory\.yaml\.j2 или inventory\.yaml"):
        load_inventory(tmp_path / "inventory.yaml")


def test_every_problem_is_listed_with_its_place(tmp_path: Path) -> None:
    message = problems(
        tmp_path,
        """
vms:
  - name: web
    vmid: 100
    node: pve
    networks: [{bridge: vmbr0, vlan: 5}]
    disks: [{size: big, datastore: fast}]
    started: maybe
  - {name: db, vmid: 101, networks: []}
sdn:
  zones: [{name: z, type: vxlan}]
""",
    )
    assert "  vms[0] (web).networks[0].vlan: неизвестное поле" in message
    assert "  vms[0] (web).disks[0].size: нужно целое число" in message
    assert "  vms[0] (web).started: нужно true или false" in message
    assert "  vms[1] (db).node: не хватает обязательного поля" in message
    assert "  sdn.zones[0] (z).peers: не хватает обязательного поля" in message


def test_password_that_looks_like_a_number(tmp_path: Path) -> None:
    text = (
        "storages: {pbs: [{resource_id: a, server: b, datastore: c, username: d, password: 987}]}"
    )
    message = problems(tmp_path, text)
    assert "storages.pbs[0].password: нужна строка" in message
    assert "987" not in message


@pytest.mark.parametrize(
    ("text", "hint"),
    [
        ("ha_groups: [{name: g}]", "ha_groups: в Proxmox VE 9 нет групп HA"),
        ("sdn: {applier: {legacy: false}}", "sdn.applier.legacy: поле удалено"),
        ("sdn: {vnets: [{name: v, zone: z, comment: c}]}", "для подписи есть поле alias"),
    ],
)
def test_removed_fields_explain_what_to_do(tmp_path: Path, text: str, hint: str) -> None:
    assert hint in problems(tmp_path, text)


def test_repeated_key(tmp_path: Path) -> None:
    message = problems(tmp_path, "pools: [{id: a}]\npools: [{id: b}]\n")
    assert "строка 3, столбец 1: ключ 'pools' указан дважды" in message


def test_broken_yaml_does_not_quote_the_line(tmp_path: Path) -> None:
    message = problems(tmp_path, "secret: [topsecret\n")
    assert "ошибка YAML" in message
    assert "topsecret" not in message


@pytest.mark.parametrize(
    ("text", "hint"),
    [
        (
            "pools: [{id: a}]\nvms:\n"
            "- {name: w, vmid: 1, node: p, networks: []}\n"
            "- {name: w, vmid: 2, node: p, networks: []}",
            "имя занято несколькими ресурсами: w",
        ),
        (
            "vms: [{name: a, vmid: 1, node: p, networks: []}]\n"
            "containers: [{name: b, vmid: 1, node: p, networks: []}]",
            "vmid занят несколькими машинами: 1",
        ),
    ],
)
def test_duplicates(tmp_path: Path, text: str, hint: str) -> None:
    assert hint in problems(tmp_path, text)


def test_yaml_merge_keys_still_work(tmp_path: Path) -> None:
    path = tmp_path / "inventory.yaml"
    path.write_text(
        PROVIDER
        + "pools:\n- &base {id: a, comment: x}\n- {<<: *base, id: b}\n- {<<: *base, id: c}\n",
        encoding="utf-8",
    )
    assert [(pool.id, pool.comment) for pool in load_inventory(path).pools] == [
        ("a", "x"),
        ("b", "x"),
        ("c", "x"),
    ]
