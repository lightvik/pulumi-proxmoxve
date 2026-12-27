"""What the models do beyond copying fields."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from proxmoxve_deploy.models import Inventory
from proxmoxve_deploy.models.access import Rbac
from proxmoxve_deploy.models.cluster import BackupJob, ClusterOptions
from proxmoxve_deploy.models.container import Container
from proxmoxve_deploy.models.storage import Upload
from proxmoxve_deploy.models.vm import ClonedVm, Vm


def vm(**fields: Any) -> Vm:
    return Vm.model_validate({"name": "web", "vmid": 100, "node": "pve", "networks": [], **fields})


def disk(**fields: Any) -> dict[str, Any]:
    return {"size": 1, "datastore": "fast", **fields}


def test_disks_are_numbered_unless_told_otherwise() -> None:
    args = vm(disks=[disk(), disk(interface="virtio0"), disk()]).sdk_args()
    assert [item["interface"] for item in args["disks"]] == ["scsi0", "virtio0", "scsi2"]


def test_two_disks_on_one_interface() -> None:
    with pytest.raises(ValidationError, match="интерфейс занят двумя дисками: scsi1"):
        vm(disks=[disk(interface="scsi1"), disk()])


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"disks": [disk()]}, "fast"),
        ({"disks": []}, "local"),
        ({"disks": [disk()], "initialization": {"datastore": "slow"}}, "slow"),
    ],
)
def test_cloud_init_drive_location(fields: dict[str, Any], expected: str) -> None:
    args = vm(**{"initialization": {}, **fields}).sdk_args()
    assert args["initialization"]["datastore_id"] == expected


def with_password(password: str, **fields: Any) -> Vm:
    return vm(initialization={"user_account": {"password": password}}, **fields)


@pytest.mark.parametrize("password", ["a: b", "a #b", "'a", "@a", "yes", "0123", "a\nb", " a"])
def test_password_that_breaks_cloud_init(password: str) -> None:
    with pytest.raises(ValidationError, match="openssl passwd -6"):
        with_password(password)
    with_password(password, clone={"vm_id": 900})
    with_password(password, operating_system={"type": "win11"})


@pytest.mark.parametrize(
    "password", ["", "a:b#c", "a'b\"c\\", "1234", "$6$salt$ab/c.d", "длинный пароль"]
)
def test_password_that_cloud_init_reads(password: str) -> None:
    with_password(password)


def test_kept_settings_are_neither_set_nor_compared() -> None:
    guest = vm(started="keep", on_boot="keep", startup="keep")
    assert not {"started", "on_boot", "startup"} & guest.sdk_args().keys()
    assert {"started", "onBoot", "startup"} <= set(guest.ignore_changes())


def test_configured_disk_speed_is_compared() -> None:
    guest = vm(disks=[disk(), disk(speed={"read": 100})])
    speeds = [path for path in guest.ignore_changes() if path.startswith("disks")]
    assert speeds == ["disks[0].speed"]


@pytest.mark.parametrize(
    ("options", "expected"), [({}, ["prod", "web"]), ({"case_sensitive": True}, ["Prod", "web"])]
)
def test_tags_look_like_in_proxmox(options: dict[str, Any], expected: list[str]) -> None:
    guest = {"name": "web", "vmid": 100, "node": "pve", "networks": []}
    inventory = Inventory.model_validate(
        {
            "provider": {"endpoint": "https://pve:8006"},
            "vms": [{**guest, "tags": ["web", "Prod"]}, {**guest, "name": "db", "vmid": 101}],
            "cluster_misc": {"options": {"tag_style": options}},
        }
    )
    assert [item.sdk_args()["tags"] for item in inventory.vms] == [expected, ["pulumi"]]


def test_description_ends_like_in_proxmox() -> None:
    assert ClusterOptions(description="Lab").sdk_args() == {"description": "Lab\n"}


def test_permissions_listed_separately_are_left_to_that_list() -> None:
    acl = {"name": "a", "path": "/", "role_id": "Op", "group_id": "ops"}
    rbac = Rbac.model_validate({"groups": [{"name": "ops"}, {"name": "dev"}], "acls": [acl]})
    assert [group.ignore_changes() for group in rbac.groups] == [["acls"], []]


def test_permissions_in_two_places() -> None:
    entry = {"path": "/", "role_id": "Op"}
    with pytest.raises(ValidationError, match="права ops заданы в двух местах"):
        Rbac.model_validate(
            {
                "groups": [{"name": "ops", "acls": [entry]}],
                "acls": [{"name": "a", "group_id": "ops", **entry}],
            }
        )


def test_empty_text_means_not_set() -> None:
    args = vm(pool_id="", agent={"timeout": ""}).sdk_args()
    assert "pool_id" not in args
    assert "timeout" not in args["agent"]


def test_container_defaults() -> None:
    container = Container.model_validate(
        {"name": "dns", "vmid": 200, "node": "pve", "networks": [{"bridge": "a"}, {"bridge": "b"}]}
    )
    args = container.sdk_args()
    assert "name" not in args
    assert args["initialization"] == {"hostname": "dns"}
    assert [item["name"] for item in args["network_interfaces"]] == ["eth0", "eth1"]


def test_cloned_vm_id_is_text() -> None:
    clone = ClonedVm.model_validate(
        {"name": "app", "vmid": 300, "node": "pve", "clone": {"source_vm_id": 900}}
    )
    assert clone.sdk_args()["resource_id"] == "300"


def test_backup_accepts_numbers() -> None:
    job = BackupJob.model_validate(
        {
            "name": "nightly",
            "storage": "pbs",
            "schedule": "02:00",
            "vmids": [100],
            "prune_backups": {"keep-last": 3},
        }
    )
    args = job.sdk_args()
    assert (args["vmids"], args["prune_backups"]) == (["100"], {"keep-last": "3"})


@pytest.mark.parametrize(
    "sources", [{}, {"source_file": {"path": "a"}, "source_raw": {"file_name": "a", "data": "b"}}]
)
def test_upload_needs_one_source(sources: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="либо source_file, либо source_raw"):
        Upload.model_validate({"name": "a", "node": "pve", "datastore": "local", **sources})
