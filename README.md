# ODCS Data Vault

A reference architecture for contract-governed data delivery from PostgreSQL to a BigQuery Data Vault. The repository combines ODCS 3.2.0, datacontract-cli, dlt, Dataform, OpenTofu, NiceGUI and GitHub Actions.

The central rule is that the reviewed ODCS contract is the agreement, while dlt's schema contract controls how an individual load responds to physical change. One must never silently regenerate the other.

## Current status

This repository contains the initial working foundation:

- A standard-library CLI and NiceGUI entry point sharing the same application services.
- ODCS source and consumer-product contracts.
- A local PostgreSQL fixture with selected and excluded tables.
- Contract-to-source schema-drift models and controlled, strict and availability policies.
- A dlt PostgreSQL-to-BigQuery pipeline definition.
- A minimal Dataform Raw Vault and information mart.
- OpenTofu for foundational GCP resources and an automation specification for GitHub Actions.

Local unit tests and static checks can run without GCP. Real BigQuery loads, Dataform executions and OpenTofu applies require a configured GCP project. They are not claimed to be verified until the GCP end-to-end workflow has passed.

## Architecture

```text
PostgreSQL -> source contract tests -> dlt -> BigQuery retail_raw
                                                   |
                                                   v
                                      Dataform staging and Raw Vault
                                                   |
                                                   v
                                      information_marts.customer_orders
                                                   |
                                                   v
                                         consumer ODCS verification
```

The `odcs-control` CLI coordinates these steps. NiceGUI is an optional observer and operator interface, not a runtime dependency of ingestion or CI.

## Repository guide

| Path | Purpose |
| --- | --- |
| `contracts/` | Reviewed ODCS contracts and immutable release snapshots |
| `config/` | Environment, pipeline and drift-policy configuration |
| `src/odcs_control/` | CLI, application services, domain logic and adapters |
| `dataform/` | Dataform declarations, Data Vault models and assertions |
| `terraform/` | GCP bootstrap, reusable modules and environments |
| `fixtures/` | Synthetic PostgreSQL schema and data |
| `scenarios/` | Reversible schema-drift demonstrations |
| `tests/` | Unit, integration and GCP end-to-end tests |
| `docs/automation.md` | Planned pull-request, deployment and scheduled-alignment automation |
| `contracts/showcase/` | Portable v3.2.0 showcase contract for the generic sandbox |
| `sample_data/` | Green (valid) and red (contract-breaching) demo payloads |
| `terraform/examples/quickstart/` | Zero-friction sandbox root: local state, ADC, sandbox defaults |

The `terraform/` path, `.tf` files and `terraform` configuration blocks remain Terraform-compatible because OpenTofu consumes the same HCL and state format. The committed provider lockfiles use the OpenTofu registry.

## Local setup

Prerequisites: Python 3.15.2, uv 0.14.0 or a later 0.14 release, Docker and Node.js 26.15.1 LTS. A devcontainer is provided for browser-based development.

The Python toolchain uses the Astral stack throughout: uv for interpreters, environments and dependencies, `uv_build` for packaging, Ruff for linting and formatting, and ty for type checking. Development tools are defined in uv's native `dependency-groups` and executed with `uv run`.

The headless core has only two direct runtime libraries: Pydantic for validated settings and PyYAML for ODCS and repository configuration. The CLI uses `argparse` from the standard library. dlt and NiceGUI 4.2 remain separate extras. `make setup` installs Dataform CLI 3.2.1 from the npm manifest and datacontract-cli 1.3.0 as an isolated Python 3.15 uv tool. Upstream currently declares support through Python 3.14, so Python 3.15 is an intentional compatibility test rather than a claim of official support.

Dependabot checks Python, npm, OpenTofu, GitHub Actions, Docker and devcontainer dependencies every Monday at 06:00 UTC. It opens reviewable update pull requests but never merges them automatically. The expanded configuration takes effect when it reaches the default branch. See `docs/automation.md`.

```bash
make setup
cp .env.example .env
set -a; . ./.env; set +a
make source-up
uv run odcs-control doctor
uv run odcs-control config validate
uv run odcs-control drift scan retail_postgres
uv run odcs-control contracts lint
```

Run checks:

```bash
make check
make test
```

Start the read-only NiceGUI dashboard:

```bash
make ui
```

## Sandbox quickstart

The quickest way to see the whole pattern is the generic GCP sandbox. Prerequisites:

- A GCP project you can create and destroy resources in (near-zero cost; the sandbox uses BigQuery and one small bucket).
- Application Default Credentials: `gcloud auth application-default login`.
- `make setup` completed once.

Three commands (plus teardown):

```bash
export GCP_PROJECT=your-gcp-project
make up         # compile the showcase contract, then tofu init + apply the quickstart
make demo-pass  # load sample_data/green, pass the contract gate, build the vault
make demo-fail  # load sample_data/red: the contract gate halts before Dataform runs
make down       # tofu destroy removes everything
```

Before `make up`, copy `terraform/examples/quickstart/terraform.tfvars.example` to `terraform.tfvars` in the same directory and set your project ID. `sandbox run` configures Dataform for you: it writes the gitignored `dataform/.df-credentials.json` (ADC-based) and points `dataform/workflow_settings.yaml` at your project, then runs only the generated sandbox models, never the curated retail example. Restore the placeholder afterwards with `git checkout -- dataform/workflow_settings.yaml` if you want a clean tree. Optional overrides: `GCP_LOCATION` (default `US`, keep it aligned with the quickstart `region`), `DATASET_PREFIX` and `ENV`.

The showcase contract (`contracts/showcase/sandbox_retail/`) is portable: its BigQuery server interpolates `${GCP_PROJECT}`, `${DATASET_PREFIX:-odcs_demo}`, `${GCP_LOCATION:-US}` and `${ENV:-sandbox}`, so anyone can clone, set a project ID and run. `odcs-control contracts compile` turns it into two deterministic artefacts: `generated_contracts.auto.tfvars.json` for the OpenTofu quickstart and `dataform/includes/contracts.json`, which the generated Dataform JavaScript uses to build staging views, SHA256 hash keys with collision codes, hashdiffs, incremental hubs, satellites and links, and uniqueness assertions.

To add your own contract, copy the showcase directory, keep `apiVersion: v3.2.0`, adjust the schema and Data Vault `customProperties`, then run `uv run odcs-control contracts lint` and `uv run odcs-control contracts compile`.

## Core commands

```bash
# Inspect configuration and contracts
odcs-control doctor
odcs-control config validate
odcs-control contracts lint
odcs-control contracts test --contract retail_source --server postgres
odcs-control contracts changelog --contract retail_source --against origin/main
odcs-control contracts breaking --contract retail_source --against origin/main

# Read-only drift inspection
odcs-control drift scan retail_postgres
odcs-control drift explain RUN_ID

# Individual pipeline stages
odcs-control ingest run retail_postgres --policy controlled
odcs-control transform compile
odcs-control transform run

# Read-only verification
odcs-control verify source retail_postgres
odcs-control verify raw retail_postgres
odcs-control verify products
odcs-control verify all

# Full coordinated pipeline
odcs-control pipeline run retail_postgres --policy controlled

# Demonstrations
odcs-control scenarios list
odcs-control scenarios apply additive-attribute
odcs-control scenarios revert additive-attribute
odcs-control scenarios run additive-attribute --policy controlled
odcs-control scenarios reset

# Run evidence, local performance and UI
odcs-control runs list
odcs-control runs show RUN_ID
odcs-control performance run
odcs-control ui serve --port 8080
```

Use `uv run` before these commands during development, or install the project into your environment. Global options come before the command group:

```bash
odcs-control --env dev --format json drift scan retail_postgres
```

## Drift profiles

- `controlled`: additive columns may evolve in raw landing, while tables and data-type changes freeze.
- `strict`: tables, columns and data-type changes freeze.
- `availability`: uncontracted values are discarded, while table and data-type changes freeze.

A dropped contracted field is detected by source metadata inspection. A business-key change always requires architectural review, regardless of the dlt policy.

## GCP deployment

OpenTofu bootstrap creates the remote-state and GitHub identity foundations. Environment deployments create BigQuery datasets, artefact storage, service accounts and a Dataform repository. Cloud Run execution, hosted NiceGUI and Cloud SQL are later roadmap phases.

```bash
make infra-bootstrap
make infra-init ENV=dev
make infra-plan ENV=dev
make infra-apply ENV=dev
make infra-destroy ENV=dev
```

Do not run the destructive commands against a shared project without reviewing the plan. GitHub Actions workflow files still need to be added by a connection with the `workflow` permission. Once added, deployment and scheduled workflows should remain disabled until `GCP_DEPLOY_ENABLED` is explicitly set to `true` and the required workload-identity settings are configured. See `docs/automation.md`.

## Governance

- `scan`, `verify`, `lint`, `changelog` and `breaking` are read-only.
- `ingest run`, `transform run` and `pipeline run` may change data-platform state.
- OpenTofu alone owns GCP infrastructure.
- Dataform declares dlt raw tables but does not own their physical ingestion schema.
- Approved ODCS contracts change through pull requests, not through inference from a successful load.

See `docs/` for the operating model and `docs/adr/` for significant decisions.

## Licence

MIT
