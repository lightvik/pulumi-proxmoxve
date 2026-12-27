FROM oraclelinux:10-slim

RUN microdnf install -y python3 python3-pip tar gzip \
    && microdnf clean all

COPY requirements.txt /app/requirements.txt
RUN pip3 install --no-cache-dir -r /app/requirements.txt

# The CLI and the provider plugin must match the Python packages, so take the versions from them.
# The checksums belong to these versions and change with them, see AGENTS.md.
# The archive carries runtimes for every language; only the Python one is needed.
ARG PULUMI_SHA256=4b7eb35ecf9491ef3bb8f61a2c84f28ebdef07b8a04c53140f4550e364039125
ARG PROXMOXVE_SHA256=6a34db659b82eea72d70f5683ba0cc5b4c91665189a780ebdf76151821aae03b
RUN version() { python3 -c "import sys, importlib.metadata as m; print(m.version(sys.argv[1]))" "$1"; } \
    && PULUMI="$(version pulumi)" \
    && PROXMOXVE="$(version pulumi-proxmoxve)" \
    && curl -fsSLo /tmp/pulumi.tgz "https://get.pulumi.com/releases/sdk/pulumi-v${PULUMI}-linux-x64.tar.gz" \
    && echo "${PULUMI_SHA256}  /tmp/pulumi.tgz" | sha256sum --check \
    && tar -xzf /tmp/pulumi.tgz -C /usr/local/bin --strip-components=1 --wildcards \
        'pulumi/pulumi' 'pulumi/pulumi-language-python*' \
    && rm /tmp/pulumi.tgz \
    && pulumi plugin install resource proxmoxve "${PROXMOXVE}" --checksum "${PROXMOXVE_SHA256}" \
        --server "https://github.com/muhlba91/pulumi-proxmoxve/releases/download/v${PROXMOXVE}"

ENV PULUMI_BACKEND_URL=file:///workspace/pulumi-state \
    PULUMI_CONFIG_PASSPHRASE="" \
    PULUMI_PYTHON_CMD=python3 \
    PULUMI_SKIP_UPDATE_CHECK=true \
    PYTHONPATH=/app

WORKDIR /workspace

COPY proxmoxve_deploy/ /app/proxmoxve_deploy/

ENTRYPOINT ["python3", "-m", "proxmoxve_deploy"]
