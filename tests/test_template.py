from __future__ import annotations

import io
import json
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from proxmoxve_deploy.errors import UserError
from proxmoxve_deploy.template import render


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    (tmp_path / "vars").mkdir()
    return tmp_path


def rendered(workspace: Path, text: str) -> str:
    template = workspace / "inventory.yaml.j2"
    template.write_text(text, encoding="utf-8")
    return render(template)


def test_environment(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOKEN", 'a"b: c')
    monkeypatch.delenv("MISSING", raising=False)
    assert rendered(workspace, "{{ env.TOKEN | tojson }}") == '"a\\"b: c"'
    assert rendered(workspace, "{{ env.MISSING | default('x') }}{% if env.MISSING %}y{% endif %}")


@pytest.mark.parametrize(
    "expression",
    [
        "env.MISSING",
        "env.MISSING | tojson",
        "env.MISSING | int",
        "[env.MISSING]",
        "env.MISSING + 1",
    ],
)
def test_forgotten_variable(
    workspace: Path, monkeypatch: pytest.MonkeyPatch, expression: str
) -> None:
    monkeypatch.delenv("MISSING", raising=False)
    with pytest.raises(UserError, match=r"^inventory\.yaml\.j2:2: не задана .* MISSING$"):
        rendered(workspace, f"a: 1\nb: {{{{ {expression} }}}}")


@pytest.mark.parametrize("text", ["{{ data.nope }}", "{% for i in data.nope %}{% endfor %}"])
def test_missing_value_is_an_error(workspace: Path, text: str) -> None:
    with pytest.raises(UserError, match="nope"):
        rendered(workspace, "{% set data = {'a': 1} %}" + text)


def test_loaded_yaml_is_read_like_the_inventory(workspace: Path) -> None:
    (workspace / "hosts.yaml").write_text("mac: 52:54:00:22:01:50\nn: 3\nf: 1.5", encoding="utf-8")
    text = "{% set h = load_yaml('hosts.yaml') %}{{ h.mac }} {{ h.n + h.f }}"
    assert rendered(workspace, text) == "52:54:00:22:01:50 4.5"
    (workspace / "hosts.yaml").write_text("a: 1\na: 2", encoding="utf-8")
    with pytest.raises(UserError, match="hosts.yaml: ошибка YAML\n.*ключ 'a' указан дважды"):
        rendered(workspace, text)


def test_other_files(workspace: Path) -> None:
    (workspace / "vars" / "plain.yaml").write_text("size: 3", encoding="utf-8")
    (workspace / "vars" / "nested.yaml.j2").write_text(
        "size: {{ load_yaml('vars/plain.yaml').size + 1 }}", encoding="utf-8"
    )
    (workspace / "vars" / "key.pem").write_text("line 1\nline 2\n", encoding="utf-8")
    assert rendered(workspace, "{{ load_yaml('vars/nested.yaml.j2').size }}") == "4"
    assert rendered(workspace, "{{ load_file('vars/key.pem') | tojson }}") == '"line 1\\nline 2\\n"'


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{{ load_yaml('nope.yaml') }}", "nope.yaml: "),
        ("a\n{% if %}", r"inventory\.yaml\.j2:2: "),
        ("{{ 1 / 0 }}", r"inventory\.yaml\.j2:1: "),
        ("{{ load_yaml('vars/bad.yaml.j2') }}", r"vars/bad\.yaml\.j2:2: 'x' is undefined"),
        ("{{ get_vm('https://pve') }}", "get_vm.*missing a required argument: 'api_token'"),
    ],
)
def test_errors_name_the_place(workspace: Path, text: str, message: str) -> None:
    (workspace / "vars" / "bad.yaml.j2").write_text("a: 1\nb: {{ x }}", encoding="utf-8")
    with pytest.raises(UserError, match=message):
        rendered(workspace, text)


def test_api_functions(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[urllib.request.Request] = []

    def answer(request: urllib.request.Request, **_options: Any) -> io.BytesIO:
        requests.append(request)
        return io.BytesIO(json.dumps({"data": [{"name": "web", "cidr": "10.0.0.0/24"}]}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", answer)
    text = """{% set url, token = 'https://pve:8006/', 'root@pam!t=secret' %}
{{ get_vms(url, token, 'pve1', True)[0].name }}
{{ get_file(url, token, 'pve1', datastore_id='local', file_id='iso/a.iso')[0].name }}
{{ sdn.fabric.node.get_ospf(url, token, 'f', 'n')[0].name }}
{{ sdn.get_subnet(url, token, 'net', '10.0.0.0/24').name }}
{{ proxmox_get(url, token, '/pools', type='vm')[0].name }}"""
    assert rendered(workspace, text).split() == ["web"] * 5
    assert [
        request.full_url.removeprefix("https://pve:8006/api2/json") for request in requests
    ] == [
        "/nodes/pve1/qemu",
        "/nodes/pve1/storage/local/content/iso%2Fa.iso",
        "/cluster/sdn/fabrics/node/f/n",
        "/cluster/sdn/vnets/net/subnets",
        "/pools?type=vm",
    ]
    assert requests[0].get_header("Authorization") == "PVEAPIToken=root@pam!t=secret"
    with pytest.raises(UserError, match="в vnet net нет подсети 10.0.1.0/24"):
        rendered(workspace, "{{ sdn.get_subnet('https://pve', 't', 'net', '10.0.1.0/24') }}")


def test_api_error_has_no_token(workspace: Path) -> None:
    text = "{{ get_nodes('https://127.0.0.1:1', 'root@pam!t=secret') }}"
    with pytest.raises(UserError, match="не отвечает") as caught:
        rendered(workspace, text)
    assert "secret" not in str(caught.value)
