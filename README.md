<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="logo-dark.svg">
    <img src="logo-light.svg" alt="logo" width="660">
  </picture>
</div>

Описывает кластер Proxmox VE одним файлом и приводит его к этому описанию: создаёт, меняет и удаляет машины, контейнеры, сети, хранилища, права и остальное. Внутри — [Pulumi](https://www.pulumi.com/) и провайдер [pulumi-proxmoxve](https://github.com/muhlba91/pulumi-proxmoxve), но знать их не нужно: всё запускается из одного Docker-образа. Проверено на Proxmox VE 9.3.

## Быстрый старт

Нужны Docker и токен API. Токен создаётся на узле Proxmox, секрет показывается один раз:

```bash
pveum user token add root@pam pulumi --privsep 0
```

Возьмите за основу пример с одной машиной:

```bash
mkdir my-cluster && cd my-cluster
curl -fsSLO https://raw.githubusercontent.com/lightvik/pulumi-proxmoxve/master/examples/minimal/inventory.yaml.j2
curl -fsSL -o .env https://raw.githubusercontent.com/lightvik/pulumi-proxmoxve/master/examples/minimal/.env.example
```

Впишите в `.env` адрес, токен и пароли (без кавычек), в `inventory.yaml.j2` — узел, хранилища и `vmid`. Затем:

```bash
docker run -it --rm -v "$PWD:/workspace" --env-file .env ghcr.io/lightvik/pulumi-proxmoxve
```

Откроется меню. **Preview** покажет, что изменится, **Deploy** — покажет, спросит и применит.

> [!IMPORTANT]
> Задайте `PULUMI_CONFIG_PASSPHRASE` в `.env` до первого запуска. Этой фразой шифруются пароли в `pulumi-state/`. С пустой фразой прочитать их может любой, у кого есть каталог, а без фразы, с которой состояние создано, оно не откроется.

## Что можно описать

| Раздел | Содержимое |
| --- | --- |
| `vms`, `cloned_vms`, `containers` | Машины, лёгкие клоны, контейнеры LXC |
| `storages`, `downloads`, `uploads` | NFS, CIFS, LVM, LVM-thin, ZFS, PBS, каталоги; образы и другие файлы |
| `network_bridges`, `network_vlans`, `sdn` | Мосты и VLAN узлов; зоны, vnet, подсети, фабрики |
| `node_dns`, `node_hosts`, `node_time` | Настройки узлов |
| `firewall` | Правила кластера, узлов и машин, алиасы, наборы адресов, группы безопасности |
| `rbac` | Роли, группы, пользователи, токены, права, LDAP и OpenID |
| `pools`, `ha_rules`, `backups`, `replications` | Пулы, правила HA, резервное копирование, репликация |
| `acme` | Сертификаты узлов |
| `cluster_misc` | Настройки кластера, проброс устройств, метрики, OCI-образы, репозитории APT |

Все поля с пояснениями — в [справочнике](docs/inventory.yaml.j2), функции шаблона, в том числе запросы к Proxmox, — в [описании](docs/jinja_functions.md). Если шаблон не нужен, вместо `inventory.yaml.j2` можно положить готовый `inventory.yaml`.

Порядок создания инструмент определяет сам: машина ждёт свой образ, хранилище, мост, пул и шаблон, если они описаны рядом. Всё, что в инвентаре не описано, он считает уже существующим и не трогает.

## Команды

Без команды открывается меню, с командой инструмент выполняет её и завершается — так его запускают из скриптов и CI:

```bash
docker run --rm -v "$PWD:/workspace" --env-file .env ghcr.io/lightvik/pulumi-proxmoxve deploy --yes
```

| Команда | Действие |
| --- | --- |
| `render` | Собрать `inventory.yaml` из шаблона и проверить |
| `preview` | Показать, что изменится |
| `deploy [--yes]` | Обновить состояние, показать изменения, спросить и применить |
| `refresh` | Обновить состояние из Proxmox, ничего там не меняя |
| `destroy [имя …] [--yes]` | Удалить всё или указанные ресурсы вместе с зависимыми от них |
| `cancel` | Снять блокировку после прерванного запуска |
| `schema` | Вывести JSON Schema инвентаря — для подсказок в редакторе |
| `pulumi …` | Выполнить любую команду Pulumi: `pulumi stack`, `pulumi state unprotect` |

## Полезно знать

- **Удаление.** Ресурс, убранный из инвентаря, при `deploy` удаляется. Машину с `protect: true` инструмент удалить откажется.
- **Пересоздание.** Некоторые изменения требуют создать ресурс заново, например `node` без `migrate: true`. В `preview` такие строки начинаются с `+-`: у машины это потеря дисков.
- **Перезагрузка.** Если изменение не применить на ходу, машина перезагрузится. С `reboot_after_update: false` она продолжит работать: изменение подействует после перезагрузки вручную, а то, для чего машину надо выключить, закончится ошибкой.
- **Настройки, которыми управляют вручную.** `started`, `on_boot` и `startup` принимают `keep`: оставить как в Proxmox.
- **Состояние.** Каталог `pulumi-state/` хранит, что уже создано. Без него инструмент попытается создать всё заново, поэтому держите его в резервной копии. Одно состояние — один кластер.
- **Секреты.** В состоянии и в выводе скрыты пароли, `environment_variables` контейнеров и текст `source_raw`, но собранный `inventory.yaml` содержит их открыто. Не добавляйте в git его, `.env` и `pulumi-state/`.
- **SSH.** Нужен только для файлов `snippets` и `backup` и для `idmaps` контейнеров: этого нет в API. Настраивается в `provider.ssh`.
- **Только root@pam.** Часть настроек Proxmox не разрешает менять с токеном: создание токенов, аккаунты ACME, `kvm_arguments`, `cpu.affinity`, `hostpcis` по `id` и другие. Для них укажите в `provider` вместо токена `username` и `password`.

## Версии

Тег образа состоит из трёх частей: версия Pulumi, версия провайдера, версия инструмента — например `3.283.0-8.9.0-v0.0.1`. Для постоянной работы указывайте тег целиком, а не `latest`. Что изменилось и что сделать при обновлении, написано в [выпусках](https://github.com/lightvik/pulumi-proxmoxve/releases).

## Разработка

```bash
pip install -r requirements-dev.txt
ruff format . && ruff check . && mypy && pytest
docker build -t pulumi-proxmoxve .
```

Устройство кода и правила — в [AGENTS.md](AGENTS.md). О том, какую часть работы сделал ИИ, — в [AI.md](AI.md).
