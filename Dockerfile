FROM oraclelinux:10-slim

RUN microdnf install -y python3 python3-pip tar gzip \
    && microdnf clean all

COPY requirements.txt /app/requirements.txt
RUN pip3 install --no-cache-dir -r /app/requirements.txt

# The CLI and the provider plugin must match the Python packages, so take the versions from them.
# The archive carries runtimes for every language; only the Python one is needed.
RUN version() { python3 -c "import sys, importlib.metadata as m; print(m.version(sys.argv[1]))" "$1"; } \
    && PULUMI="$(version pulumi)" \
    && PROXMOXVE="$(version pulumi-proxmoxve)" \
    && curl -fsSL "https://get.pulumi.com/releases/sdk/pulumi-v${PULUMI}-linux-x64.tar.gz" \
        | tar -xz -C /usr/local/bin --strip-components=1 --wildcards 'pulumi/pulumi' 'pulumi/pulumi-language-python*' \
    && pulumi plugin install resource proxmoxve "${PROXMOXVE}" \
        --server "https://github.com/muhlba91/pulumi-proxmoxve/releases/download/v${PROXMOXVE}"

ARG PROJECT_VERSION=

ENV PULUMI_BACKEND_URL=file:///workspace/pulumi-state \
    PULUMI_CONFIG_PASSPHRASE="" \
    PULUMI_PYTHON_CMD=python3 \
    PULUMI_SKIP_UPDATE_CHECK=true \
    PYTHONPATH=/app/sources \
    PROJECT_VERSION=${PROJECT_VERSION}

WORKDIR /workspace

COPY sources/ /app/sources/
COPY entrypoint.py /entrypoint.py
COPY render_helpers.py /render_helpers.py

CMD ["python3", "/entrypoint.py"]
