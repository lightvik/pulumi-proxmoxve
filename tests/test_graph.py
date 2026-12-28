from __future__ import annotations

from typing import Any

import pytest

from proxmoxve_deploy.errors import UserError
from proxmoxve_deploy.graph import plan
from proxmoxve_deploy.models import Inventory

PROVIDER = {"endpoint": "https://pve:8006"}


def dependencies(**sections: Any) -> dict[str, set[str]]:
    inventory = Inventory.model_validate({"provider": PROVIDER, **sections})
    return {
        resource.resource_name(): {item.resource_name() for item in needed}
        for resource, needed in plan(inventory)
    }


def vm(name: str, vmid: int, **fields: Any) -> dict[str, Any]:
    return {"name": name, "vmid": vmid, "node": "pve", "networks": [{"bridge": "vmbr0"}], **fields}


def test_vm_waits_for_everything_it_uses() -> None:
    result = dependencies(
        vms=[
            vm(
                "web",
                100,
                pool_id="prod",
                networks=[{"bridge": "vmbr1"}],
                disks=[{"size": 1, "datastore": "fast", "import_from": "files:import/os.qcow2"}],
                cdrom={"file_id": "files:iso/tools.iso"},
                initialization={"user_data_file_id": "files:snippets/init.yaml"},
                hostpcis=[{"device": "hostpci0", "mapping": "gpu"}],
                clone={"vm_id": 900},
            ),
            vm("template", 900, template=True),
        ],
        pools=[{"id": "prod"}, {"id": "other"}],
        network_bridges=[{"node": "pve", "name": "vmbr1"}, {"node": "pve2", "name": "vmbr1"}],
        storages={
            "lvm": [{"resource_id": "fast", "volume_group": "vg"}],
            "dir": [{"resource_id": "files", "path": "/srv"}],
        },
        downloads=[
            {
                "name": "tools",
                "node": "pve",
                "datastore": "files",
                "url": "https://example.com/tools.iso",
                "filename": "tools.iso",
            }
        ],
        uploads=[
            {
                "name": "os",
                "node": "pve",
                "datastore": "files",
                "source_file": {"path": "https://example.com/dl/os.qcow2?x=1"},
            },
            {
                "name": "init",
                "node": "pve",
                "datastore": "files",
                "content_type": "snippets",
                "source_file": {"path": "init.yaml"},
            },
        ],
        cluster_misc={
            "hw_mapping_pci": [
                {"name": "gpu", "maps": [{"node": "pve", "id": "10de:1", "path": "0000:01:00.0"}]}
            ]
        },
    )
    assert result["web"] == {
        "pool-prod",
        "bridge-pve-vmbr1",
        "storage-lvm-fast",
        "storage-dir-files",
        "download-tools",
        "upload-os",
        "upload-init",
        "hw-mapping-pci-gpu",
        "template",
    }
    assert result["download-tools"] == {"storage-dir-files"}
    assert list(result).index("template") < list(result).index("web")


def test_references_outside_the_inventory_are_fine() -> None:
    assert dependencies(vms=[vm("web", 100, pool_id="manual")]) == {"web": set()}


def test_ha_follows_the_guest() -> None:
    result = dependencies(
        vms=[vm("web", 100, ha={})],
        containers=[vm("dns", 200, ha={"state": "stopped"}), vm("off", 201, ha={"enabled": False})],
        ha_rules=[
            {
                "name": "apart",
                "type": "resource-affinity",
                "affinity": "negative",
                "resources": ["vm:100", "ct:200"],
            }
        ],
    )
    assert result["ha-resource-web"] == {"web"}
    assert result["ha-resource-dns"] == {"dns"}
    assert "ha-resource-off" not in result
    assert result["ha-rule-apart"] == {"ha-resource-web", "ha-resource-dns"}


def test_ha_decides_whether_the_guest_runs() -> None:
    def started(**fields: Any) -> object:
        inventory = Inventory.model_validate(
            {"provider": PROVIDER, "vms": [vm("web", 100, **fields)]}
        )
        return inventory.vms[0].sdk_args().get("started")

    assert started(ha={"state": "stopped"}) is False
    assert started(ha={"state": "started"}) is None
    assert started(ha={"state": "stopped"}, started=True) is True
    assert started(ha={"state": "stopped", "enabled": False}) is None


SDN = {
    "zones": [{"name": "z", "type": "simple"}],
    "vnets": [{"name": "v", "zone": "z"}],
    "subnets": [{"cidr": "10.0.0.0/24", "vnet": "v"}],
}


def test_sdn_is_applied_before_guests_use_it() -> None:
    result = dependencies(
        sdn={**SDN, "applier": {}}, vms=[vm("web", 100, networks=[{"bridge": "v"}])]
    )
    [applier] = [name for name in result if name.startswith("sdn-applier-")]
    [finalizer] = [name for name in result if name.startswith("sdn-finalizer-")]
    assert result["sdn-subnet-10.0.0.0-24"] == {"sdn-vnet-v", finalizer}
    assert result[applier] == {"sdn-zone-z", "sdn-vnet-v", "sdn-subnet-10.0.0.0-24"}
    assert result["web"] == {"sdn-vnet-v", applier}
    assert result[finalizer] == set()


def test_any_sdn_change_makes_a_new_applier() -> None:
    def names(mtu: int) -> set[str]:
        sdn = {**SDN, "zones": [{"name": "z", "type": "simple", "mtu": mtu}], "applier": {}}
        return {name for name in dependencies(sdn=sdn) if name.startswith(("sdn-a", "sdn-f"))}

    assert len(names(1450)) == 2
    assert names(1450) == names(1450)
    assert not names(1450) & names(1400)


def test_cluster_firewall_starts_after_the_rules_that_keep_access() -> None:
    result = dependencies(
        vms=[vm("web", 100)],
        firewall={
            "cluster": {"enabled": True},
            "aliases": [{"name": "admin", "cidr": "10.0.0.1"}],
            "ipsets": [{"name": "trusted", "cidrs": [{"name": "dc/admin"}]}],
            "security_groups": [
                {
                    "name": "ssh",
                    "rules": [{"type": "in", "action": "ACCEPT", "source": "+dc/trusted"}],
                }
            ],
            "rules": [
                {"name": "cluster", "rules": [{"security_group": "ssh"}]},
                {"name": "web", "node_name": "pve", "vm_id": 100, "rules": [{"action": "DROP"}]},
            ],
        },
    )
    assert result["fw-ipset-trusted"] == {"fw-alias-admin"}
    assert result["fw-security-group-ssh"] == {"fw-ipset-trusted"}
    assert result["fw-rules-cluster"] == {"fw-security-group-ssh"}
    assert result["fw-rules-web"] == {"web"}
    assert result["cluster-firewall"] == {
        "fw-alias-admin",
        "fw-ipset-trusted",
        "fw-security-group-ssh",
        "fw-rules-cluster",
    }


def test_guests_may_have_addresses_of_the_same_name() -> None:
    def rules(guest: dict[str, Any], source: str) -> dict[str, Any]:
        return {"name": f"{guest}", "rules": [{"action": "ACCEPT", "source": source}], **guest}

    web, ct = {"vm_id": 100}, {"container_id": 101}
    addresses = [{"name": "office", "cidr": "10.0.0.1", **guest} for guest in ({}, web, ct)]
    result = dependencies(
        vms=[vm("web", 100)],
        firewall={
            "aliases": addresses,
            "ipsets": [{"name": "ipfilter-net0", "cidrs": [{"name": "office"}], **web}]
            + [{"name": "ipfilter-net0", "cidrs": [{"name": "guest/office"}], **ct}],
            "rules": [
                rules(web, "+guest/ipfilter-net0,dc/office"),
                rules(ct, "+ipfilter-net0"),
            ],
        },
    )
    assert result["fw-alias-100-office"] == {"web"}
    assert result["fw-ipset-100-ipfilter-net0"] == {
        "web",
        "fw-alias-100-office",
        "fw-alias-office",
    }
    assert result["fw-ipset-101-ipfilter-net0"] == {"fw-alias-101-office"}
    assert result[f"fw-rules-{web}"] == {"web", "fw-ipset-100-ipfilter-net0", "fw-alias-office"}
    assert result[f"fw-rules-{ct}"] == {"fw-ipset-101-ipfilter-net0"}


def test_access_objects_follow_each_other() -> None:
    result = dependencies(
        rbac={
            "acls": [
                {"name": "a", "path": "/", "role_id": "Ops", "token_id": "bob@corp!ci"},
            ],
            "user_tokens": [{"name": "ci", "user_id": "bob@corp"}],
            "users": [{"name": "bob@corp", "groups": ["ops"]}],
            "groups": [{"name": "ops"}],
            "roles": [{"name": "Ops", "privileges": ["VM.Audit"]}],
            "realm_ldap": [{"name": "corp", "server1": "ldap", "base_dn": "dc=corp"}],
        }
    )
    assert result["user-bob@corp"] == {"group-ops", "realm-ldap-corp"}
    assert result["user-token-ci"] == {"user-bob@corp"}
    assert result["acl-a"] == {"role-Ops", "user-token-ci"}


def test_cycle_is_reported() -> None:
    with pytest.raises(UserError, match="a → b → a"):
        dependencies(vms=[vm("a", 100, clone={"vm_id": 101}), vm("b", 101, clone={"vm_id": 100})])


def test_depends_on() -> None:
    result = dependencies(
        vms=[vm("app", 101, depends_on=["gateway", "pool-prod"]), vm("gateway", 100)],
        pools=[{"id": "prod"}],
    )
    assert result["app"] == {"gateway", "pool-prod"}
    assert result["gateway"] == set()


def test_depends_on_a_stranger() -> None:
    with pytest.raises(UserError, match="app: depends_on ссылается на gateway"):
        dependencies(vms=[vm("app", 101, depends_on=["gateway"])])
