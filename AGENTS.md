# AGENTS.md

A tool that brings a Proxmox VE cluster to the state described in one inventory file. It renders the inventory from a Jinja2 template, validates it with Pydantic and applies it with Pulumi through `pulumi-proxmoxve`. Everything runs inside one Docker image; the user mounts a directory with the inventory at `/workspace`.

## How a run works

```text
inventory.yaml.j2 ── template.py ──► inventory.yaml ── loader.py ──► Inventory (models/)
                     (Jinja2, API                                        │
                      queries)                                    graph.py: plan()
                                                                         │ resources in order,
pulumi up ──► program/__main__.py: registers every resource ◄────────────┘ with dependencies
```

| Path | Purpose |
| --- | --- |
| `proxmoxve_deploy/__main__.py`, `menu.py` | Command line and menu |
| `proxmoxve_deploy/commands.py` | What the commands do |
| `proxmoxve_deploy/engine.py` | Runs the Pulumi CLI, reads the state |
| `proxmoxve_deploy/template.py`, `proxmox_api.py` | Template rendering and the functions that query Proxmox |
| `proxmoxve_deploy/loader.py` | Validates the inventory and turns errors into messages with the place in the file |
| `proxmoxve_deploy/yaml_reader.py` | Reads YAML without its traps: base-60 and octal numbers, dates, repeated keys |
| `proxmoxve_deploy/models/` | One class per resource: fields, SDK class, Pulumi name, dependencies |
| `proxmoxve_deploy/graph.py` | Orders the resources |
| `proxmoxve_deploy/renames.py` | Old Pulumi names of renamed resources, taken from the state |
| `proxmoxve_deploy/program/` | The Pulumi program. Knows nothing about particular resource types |
| `docs/inventory.yaml.j2` | Reference of every field |
| `docs/known_issues.md` | Known gaps and what was never tried on a real Proxmox VE |
| `examples/` | Inventories to start from |
| `tests/compat/` | An inventory and what version 0.0.1 registered for it |
| `lab/` | A throwaway Proxmox VE for checks before a release |

## Adding a resource or a field

1. Describe it in `models/`. A resource is a subclass of `Resource` with `sdk_class` and `label`. Fields are named like the SDK arguments; use `serialization_alias` where the inventory name differs. Secrets, and free text that may hold them, are `SecretStr`. Set `id_field` if the ID in Proxmox equals `name` by default.
2. Add the resource to its section in `Inventory`.
3. An empty value (`field:` or `field: ""`) means "not set" in every model; do not handle it again.
4. `provides()` and `requires()` connect it with other resources through string keys such as `storage:local`. A key nobody provides is ignored.
5. Describe every field in `docs/inventory.yaml.j2`, in Russian.

The tests then check the rest: `test_contract.py` compares the models with the SDK, `test_docs.py` renders the reference, registers it in a mock engine and requires every field to be there.

## Rules

- **Never change `label`, the project name or the stack name.** They are part of the state: Pulumi would delete the resource and create it again, for a VM together with its disks. If the SDK class changes, register the resource with an alias of the old type. If a name has to change, add the old one to `renames.py`. `test_compat.py` guards this: it compares with what version 0.0.1 registered.
- Messages for the user are in Russian and say what to do. They never contain values from the inventory: those may be secrets.
- Errors the user can fix are `UserError`. Everything else should fail with a traceback.
- Mocks accept values that the real provider rejects. Before a release, run `preview` of the reference and go through the checks in `lab/README.md` on a throwaway Proxmox VE.
- Keep `docs/known_issues.md` current: remove what you fixed or tried on a real Proxmox VE, add what you found and left.

## Checks

```bash
pip install -r requirements-dev.txt
ruff format . && ruff check . && mypy && pytest
shellcheck lab/pve.sh
```

## Updating versions and releasing

Versions live in `requirements.txt`; the Dockerfile takes the CLI and the provider plugin from there. Their checksums are in the Dockerfile and change with the versions: the build fails on a mismatch. Take the `linux-x64` line of `https://get.pulumi.com/releases/sdk/pulumi-<version>-checksums.txt` and the `linux-amd64` line of `pulumi-proxmoxve_<version>_checksums.txt` in the provider release. After an update run the tests: `test_contract.py` lists new, removed and renamed SDK arguments.

A release is a tag `<pulumi>-<pulumi-proxmoxve>-v<tool>` on `master`, the last part being `__version__` from `proxmoxve_deploy/__init__.py`. The workflow checks that they match, builds the image and pushes it under this tag and `latest`.
