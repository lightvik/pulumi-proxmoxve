#!/usr/bin/env bash
# A throwaway Proxmox VE in a local QEMU machine, to try the tool on before a release.
# How to use it: lab/README.md
set -euo pipefail

ISO=proxmox-ve_9.3-1.iso
ISO_SHA256=cc4fc97b9ac3a5712ad5b665195753571923a18e11f5c2ebb113fdc29a50bd36
# Tried in this order. A slow one is left for the next, which continues the same file.
MIRRORS=(
    https://enterprise.proxmox.com/iso
    https://mirrors.tuna.tsinghua.edu.cn/proxmox/iso
    https://mirrors.ustc.edu.cn/proxmox/iso
)

CPUS=${LAB_CPUS:-4}
MEMORY=${LAB_MEMORY:-8192} # MiB
API_PORT=${LAB_API_PORT:-18006}
SSH_PORT=${LAB_SSH_PORT:-18022}
DISPLAY_TYPE=${LAB_DISPLAY:-none}
IMAGE=${LAB_IMAGE:-pulumi-proxmoxve}

LAB=$(cd "$(dirname "$0")" && pwd)
WORK=$LAB/.work
SHARE=$WORK/workspace # /workspace of the tool
KEY=$WORK/ssh_key
PID=$WORK/qemu.pid
BASE=$WORK/base.qcow2 # the node right after the installation, never written to again
DISK=$WORK/disk.qcow2 # what has changed since then

say() { printf '\033[1m%s\033[0m\n' "$*" >&2; }
fail() {
    printf '\033[31m%s\033[0m\n' "$*" >&2
    exit 1
}

running() {
    # After a reboot of the host the number may belong to another process.
    [[ -f $PID ]] && grep -qsF "$WORK/" "/proc/$(<"$PID")/cmdline"
}

node() {
    # -F: the user's own SSH settings, such as a proxy, do not apply here.
    ssh -F /dev/null -i "$KEY" -p "$SSH_PORT" -o ConnectTimeout=5 -o LogLevel=ERROR \
        -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null root@127.0.0.1 "$@"
}

machine() { # disk, network options, other options
    local disk=$1 network=$2
    shift 2
    ${LIMIT:+timeout "$LIMIT"} \
        qemu-system-x86_64 -enable-kvm -machine q35 -cpu host -smp "$CPUS" -m "$MEMORY" \
        -display "$DISPLAY_TYPE" -monitor none \
        -drive "file=$disk,if=virtio,discard=unmap,cache=unsafe" \
        -nic "user,model=virtio-net-pci$network" "$@"
}

download() {
    local iso=$WORK/$ISO mirror limit
    [[ -f $iso ]] && return
    for mirror in "${MIRRORS[@]}"; do
        limit=(--speed-limit 2000000 --speed-time 15)
        [[ $mirror == "${MIRRORS[-1]}" ]] && limit=()
        say "Скачиваю $mirror/$ISO"
        curl -fL --progress-bar -C - "${limit[@]}" -o "$iso.part" "$mirror/$ISO" && break
    done
    sha256sum --check --status <<<"$ISO_SHA256  $iso.part" ||
        fail "Образ скачан не полностью или повреждён. Повторите, а если не поможет, удалите $iso.part"
    mv "$iso.part" "$iso"
}

install() {
    local disk=$WORK/new.qcow2 token
    [[ -f $KEY ]] || ssh-keygen -q -t ed25519 -N '' -C pulumi-proxmoxve-lab -f "$KEY"
    cat >"$WORK/answer.toml" <<ANSWER
[global]
keyboard = "en-us"
country = "us"
fqdn = "pve.lab.test"
mailto = "root@lab.test"
timezone = "UTC"
root-password = "$(openssl rand -hex 16)"
root-ssh-keys = ["$(<"$KEY.pub")"]
reboot-mode = "power-off"

[network]
source = "from-dhcp"

[disk-setup]
filesystem = "ext4"
disk-list = ["vda"]
ANSWER
    say "Готовлю установку без вопросов"
    docker build -q -t pulumi-proxmoxve-lab - <"$LAB/Dockerfile" >/dev/null
    docker run --rm --user "$(id -u):$(id -g)" -v "$WORK:/work" pulumi-proxmoxve-lab \
        prepare-iso "/work/$ISO" --fetch-from iso --answer-file /work/answer.toml \
        --output /work/auto.iso --tmp /work >/dev/null

    say "Устанавливаю Proxmox VE, это несколько минут"
    qemu-img create -q -f qcow2 "$disk" 40G
    # The installer switches the machine off at the end. After an error it waits for a key instead.
    LIMIT=20m machine "$disk" "" -cdrom "$WORK/auto.iso" -no-reboot ||
        fail "Установка не удалась. С LAB_DISPLAY=gtk будет виден экран установщика"
    rm "$WORK/auto.iso"

    say "Настраиваю узел"
    start "$disk"
    node pvesm set local --content import,iso,vztmpl,backup,snippets,rootdir,images
    token=$(node pveum user token add root@pam lab --privsep 0 --output-format json |
        sed -E 's/.*"value":"([^"]+)".*/\1/')
    mkdir -p "$SHARE"
    cat >"$SHARE/.env" <<ENV
PROXMOX_ENDPOINT=https://127.0.0.1:$API_PORT
PROXMOX_API_TOKEN=root@pam!lab=$token
VM_PASSWORD=$(openssl rand -hex 8)
PULUMI_CONFIG_PASSPHRASE=lab
ENV
    stop
    mv "$disk" "$BASE"
}

start() {
    local ports=",hostfwd=tcp:127.0.0.1:$API_PORT-:8006,hostfwd=tcp:127.0.0.1:$SSH_PORT-:22"
    machine "$1" "$ports" -daemonize -pidfile "$PID"
    for _ in {1..90}; do
        if node pvesh get /nodes/pve/status &>/dev/null; then return; fi
        sleep 2
    done
    fail "Узел не ответил за три минуты"
}

stop() {
    running || return 0
    # Otherwise the node waits minutes for machines that do not react to a shutdown.
    node 'qm list | grep -oP "^ +\K\d+" | xargs -rn1 qm stop; poweroff' || true
    for _ in {1..60}; do
        running || return 0
        sleep 1
    done
    unplug
}

unplug() { # for when the disk will not be needed
    running || return 0
    kill "$(<"$PID")"
    while running; do sleep 0.2; done
}

up() {
    local tool
    for tool in curl docker openssl qemu-img qemu-system-x86_64 ssh; do
        [[ $(command -v "$tool") ]] || fail "Нужна программа $tool"
    done
    [[ -w /dev/kvm ]] || fail "Нет доступа к /dev/kvm"
    (umask 077 && mkdir -p "$WORK")
    if [[ ! -f $BASE ]]; then
        unplug # an interrupted installation
        download
        install
    fi
    if ! running; then
        [[ -f $DISK ]] || qemu-img create -q -f qcow2 -b "$BASE" -F qcow2 "$DISK"
        say "Запускаю узел"
        start "$DISK"
    fi
    [[ -f $SHARE/inventory.yaml.j2 ]] || cp "$LAB/inventory.yaml.j2" "$SHARE/"
    say "Proxmox VE: https://127.0.0.1:$API_PORT, рабочий каталог инструмента: $SHARE"
}

reset() {
    [[ -f $BASE ]] || fail "Стенда ещё нет, создайте его командой up"
    unplug
    rm -rf "$DISK" "$SHARE/pulumi-state"
    up
}

clean() {
    [[ -d $WORK ]] || return 0
    unplug
    find "$WORK" -mindepth 1 -maxdepth 1 ! -name "$ISO" -exec rm -rf {} +
    say "Стенд удалён. Установочный образ оставлен: $WORK/$ISO"
}

tool() {
    local terminal=()
    [[ -t 0 && -t 1 ]] && terminal=(--interactive --tty)
    docker run --rm "${terminal[@]}" --network host --env-file "$SHARE/.env" \
        -v "$SHARE:/workspace" "$IMAGE" "$@"
}

command=${1:-}
case $command in
up | reset | stop | clean) "$command" ;;
ssh) node "${@:2}" ;;
tool) tool "${@:2}" ;;
*) fail "Использование: $0 up | tool [команда …] | ssh [команда …] | reset | stop | clean" ;;
esac
