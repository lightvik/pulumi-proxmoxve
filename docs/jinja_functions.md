# Функции шаблона

`inventory.yaml.j2` — шаблон [Jinja2](https://jinja.palletsprojects.com/en/stable/templates/). Он собирается в `inventory.yaml` при каждом запуске, до Pulumi. Все функции доступны без импорта.

Значение, которого нет, нельзя подставить или перебрать: запуск остановится и назовёт строку шаблона. Проверить его (`{% if env.X %}`) или заменить (`| default('x')`) можно.

## Переменные и файлы

| Функция | Что возвращает |
| --- | --- |
| `env.NAME` | Переменная окружения |
| `load_yaml('vars.yaml')` | Данные из YAML. Файл `*.j2` сначала собирается как шаблон |
| `load_file('id_ed25519')` | Содержимое файла строкой |

Пути считаются от каталога с `inventory.yaml.j2`.

Пароли, ключи и всё, где встречаются кавычки, `#`, `: ` или перевод строки, подставляйте через `tojson`: он ставит кавычки и экранирует.

```yaml
{% set vars = load_yaml('vars.yaml') %}
provider:
  endpoint: {{ env.PROXMOX_ENDPOINT }}
  api_token: {{ env.PROXMOX_API_TOKEN | tojson }}
  ssh:
    username: root
    private_key: {{ load_file('id_ed25519') | tojson }}
vms:
{% for name in vars.workers %}
  - name: {{ name }}
    vmid: {{ 200 + loop.index }}
    node: {{ env.PROXMOX_NODE | default('pve') }}
    networks:
      - bridge: vmbr0
{% endfor %}
```

Если фигурные скобки нужны самому Proxmox, оберните их: `"{% raw %}{{guestname}}{% endraw %}"`.

## Запросы к Proxmox

Каждая функция — запрос `GET` к API Proxmox, который возвращает то же, что и API: словарь или список словарей. Ниже перечислены основные поля, остальные — в [описании API](https://pve.proxmox.com/pve-docs/api-viewer/). Флаги приходят числами: `1` — да.

Первые два аргумента — адрес и токен, затем аргументы из таблицы, последний — `insecure=True`, если сертификат не проверять.

```yaml
{% set url, token = env.PROXMOX_ENDPOINT, env.PROXMOX_API_TOKEN %}
node_time:
{% for node in get_nodes(url, token, insecure=True) %}
  - node: {{ node.node }}
    time_zone: Europe/Moscow
{% endfor %}
```

Ошибка запроса останавливает сборку шаблона. Токену нужны права на чтение того, что запрашивается (роль `PVEAuditor`).

| Функция | Аргументы | Основные поля |
| --- | --- | --- |
| `get_version` | | `version`, `release` |
| `get_nodes` | | `node`, `status`, `maxcpu`, `maxmem`, `mem` |
| `get_node` | `node_name` | `cpuinfo`, `memory`, `rootfs`, `loadavg`, `pveversion` |
| `get_dns` | `node_name` | `search`, `dns1`, `dns2`, `dns3` |
| `get_hosts` | `node_name` | `data` — текст `/etc/hosts` |
| `get_time` | `node_name` | `timezone`, `time`, `localtime` |
| `get_vms` | `node_name` | `vmid`, `name`, `status`, `template`, `tags` через `;` |
| `get_vm` | `node_name`, `vm_id` | Настройки: `name`, `cores`, `memory`, `net0`, `scsi0`, … |
| `get_containers` | `node_name` | `vmid`, `name`, `status`, `tags` через `;` |
| `get_container` | `node_name`, `vm_id` | Настройки: `hostname`, `cores`, `memory`, `net0`, `rootfs`, … |
| `get_datastores` | `node_name` | `storage`, `type`, `content` через `,`, `active`, `shared`, `avail`, `total` |
| `get_files` | `node_name`, `datastore_id` | `volid`, `content`, `format`, `size`, `ctime` |
| `get_file` | `node_name`, `datastore_id`, `file_id` | `path`, `format`, `size`, `used` |
| `get_pools` | | `poolid`, `comment` |
| `get_pool` | `pool_id` | `comment`, `members` |
| `get_haresources` | | `sid` вида `vm:100`, `state`, `max_restart`, `max_relocate` |
| `get_haresource` | `resource_id` — `vm:100` | То же для одного ресурса |
| `get_harules` | | `rule`, `type`, `resources`, `nodes`, `affinity`, `strict` |
| `get_harule` | `rule` | То же для одного правила |
| `get_replications` | | `id`, `source`, `target`, `schedule`, `disable` |
| `get_replication` | `id` | То же для одного задания |
| `backup.get_jobs` | | `id`, `storage`, `schedule`, `vmid` через `,`, `mode`, `enabled` |
| `get_users` | | `userid`, `enable`, `expire`, `email`, `comment` |
| `get_user` | `user_id` | `groups`, `tokens`, `enable`, `expire` |
| `get_groups` | | `groupid`, `users` через `,`, `comment` |
| `get_group` | `group_id` | `members`, `comment` |
| `get_roles` | | `roleid`, `privs` через `,`, `special` — встроенная |
| `get_role` | `role_id` | Словарь: право — `1` |
| `sdn.get_zones` | | `zone`, `type`, `mtu`, `nodes` |
| `sdn.get_zone` | `id` | То же для одной зоны |
| `sdn.get_vnets` | | `vnet`, `zone`, `alias`, `tag`, `vlanaware` |
| `sdn.get_vnet` | `id` | То же для одной vnet |
| `sdn.get_subnet` | `vnet`, `cidr` | `cidr`, `gateway`, `snat`, `dhcp-range` |
| `sdn.fabric.get_openfabric`, `sdn.fabric.get_ospf` | `id` | `protocol`, `ip_prefix` |
| `sdn.fabric.node.get_openfabric`, `sdn.fabric.node.get_ospf` | `fabric_id`, `node_id` | `ip`, `interfaces` |
| `hardware.get_mappings` | | `name` — виды сопоставлений: `pci`, `usb`, `dir` |
| `hardware.mapping.get_pci` | `name` | `map` — строки вида `node=pve,id=…,path=…`, `description` |
| `hardware.mapping.get_usb` | `name` | То же |
| `hardware.mapping.get_dir` | `name` | То же |
| `metrics.get_server` | `name` | `type`, `server`, `port` |
| `acme.get_accounts` | | `name` |
| `acme.get_account` | `name` | Proxmox отвечает только `root@pam` по паролю, токену — ошибка 403 |
| `acme.get_plugins` | | `plugin`, `type`, `api`, `data` |
| `acme.get_plugin` | `plugin` | То же для одного плагина |
| `apt.get_repository` | `node_name` | `files`, `standard-repos`, `errors` |

`sdn.zone.get_simple`, `sdn.zone.get_vlan`, `sdn.zone.get_qinq`, `sdn.zone.get_vxlan` и `sdn.zone.get_evpn` — то же, что `sdn.get_zone`, а `apt.standard.get_repository` — то же, что `apt.get_repository`. У функций без точки есть второе имя с окончанием `_legacy`: `get_nodes_legacy`.

Для остального есть `proxmox_get(адрес, токен, путь, insecure=False, **параметры)`:

```yaml
{% set machines = proxmox_get(url, token, '/cluster/resources', insecure=True, type='vm') %}
```
