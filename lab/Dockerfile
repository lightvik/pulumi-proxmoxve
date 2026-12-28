# Proxmox's own tool that puts the answers for an unattended installation into the ISO.
FROM debian:13-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl xorriso \
    && curl -fsSLo /usr/share/keyrings/proxmox.gpg \
        https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/proxmox.gpg] http://download.proxmox.com/debian/pve trixie pve-no-subscription" \
        > /etc/apt/sources.list.d/proxmox.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends proxmox-auto-install-assistant \
    && rm -rf /var/lib/apt/lists/*

ENTRYPOINT ["proxmox-auto-install-assistant"]
