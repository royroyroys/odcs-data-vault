# ODCS Data Vault

A reference architecture for contract-governed data delivery from PostgreSQL to a BigQuery Data Vault. The repository combines ODCS 3.2.0, datacontract-cli, dlt, Dataform, OpenTofu, NiceGUI and GitHub Actions.

The central rule is that the reviewed ODCS contract is the agreement, while dlt's schema contract controls how an individual load responds to physical change. One must never silently regenerate the other.

![NiceGUI control centre showing registered contracts and run status](docs/assets/dashboard.png)

## How the pieces fit

```mermaid
flowchart LR
    subgraph control["Control plane (reviewed, offline-checkable)"]
        contracts["ODCS 3.2.0 contracts<br/>contracts/"]
        cli["odcs-control CLI<br/>lint, compile, drift, verify"]
        tofu["OpenTofu<br/>datasets, tables, identities"]
        contracts --> cli --> tofu
    end

    subgraph data["Data plane (runs only when you say so)"]
        source["PostgreSQL fixture<br/>or sample_data payloads"]
        dlt["dlt<br/>append-only landing"]
        landing["BigQuery landing<br/>raw tables"]
        df["Dataform<br/>staging, hubs, sats, links"]
        mart["information_marts"]
        verify["Contract verification<br/>datacontract test"]
        source --> dlt --> landing --> df --> mart --> verify
    end

    contracts -. "compiled contracts.json / tfvars" .-> tofu
    contracts -. "gate before Dataform" .-> verify
    tofu -. "owns" .-> landing
```

The `odcs-control` CLI coordinates these steps. NiceGUI is an optional observer and operator interface, not a runtime dependency of ingestion or CI.

## Three ways to try it

### Stage 1: local preview, no GCP (about 5 minutes)

Prerequisites: Python 3.12 or later (3.15.2 is the tested baseline), uv 0.14.x, Docker and Node.js 26 LTS. A devcontainer is provided for browser-based development.

```bash
make setup
cp .env.example .env
set -a; . ./.env; set +a
make source-up
uv run odcs-control drift scan retail_postgres
uv run odcs-control scenarios run additive-attribute --policy controlled
make ui          # the dashboard shown above, on port 8080
make docs-export # static HTML contract catalog under .artifacts/contract-catalog/
```

Reversible drift scenarios ship in the box:

```text
$ odcs-control scenarios list
{
  "scenarios": [
    "additive-attribute",
    "business-key-change",
    "incompatible-type",
    "removed-attribute"
  ]
}
```

`make check` runs everything that can be checked without credentials: Ruff, ty, 38 unit tests, contract lint, compiled-artefact freshness, Dataform compile and OpenTofu fmt/validate.

### Stage 2: GCP sandbox, near-zero cost (about 10 minutes)

Prerequisites: a GCP project you can create and destroy resources in, `gcloud auth application-default login`, and `make setup` completed once.

```bash
export GCP_PROJECT=your-gcp-project
cp terraform/examples/quickstart/terraform.tfvars.example terraform/examples/quickstart/terraform.tfvars
# edit terraform.tfvars: project_id = your project
make up         # compile the showcase contract, then tofu init + apply the quickstart
make demo-pass  # load sample_data/green, pass the contract gate, build the vault
make demo-fail  # load sample_data/red: the contract gate halts before Dataform runs
make down       # tofu destroy removes everything
```

`sandbox run` configures Dataform for you: it writes the gitignored `dataform/.df-credentials.json` (ADC-based) and points `dataform/workflow_settings.yaml` at your project, then runs only the generated sandbox models, never the curated retail example. Restore the placeholder afterwards with `git checkout -- dataform/workflow_settings.yaml` if you want a clean tree. Optional overrides: `GCP_LOCATION` (default `US`, keep it aligned with the quickstart `region`), `DATASET_PREFIX` and `ENV`.

Re-run `demo-pass` freely: landing is append-only and the vault is incremental, so hubs never duplicate and satellites only grow when a hashdiff changes. To watch history build, change one field in `sample_data/green/customers.json`, re-run `demo-pass`, and inspect the new satellite row.

The showcase contract (`contracts/showcase/sandbox_retail/`) is portable: its BigQuery server interpolates `${GCP_PROJECT}`, `${DATASET_PREFIX:-odcs_demo}`, `${GCP_LOCATION:-US}` and `${ENV:-sandbox}`, so anyone can clone, set a project ID and run. `odcs-control contracts compile` turns it into two deterministic artefacts: `generated_contracts.auto.tfvars.json` for the OpenTofu quickstart and `dataform/includes/contracts.json`, which the generated Dataform JavaScript uses to build staging views, SHA256 hash keys with collision codes, hashdiffs, incremental hubs, satellites and links, and uniqueness assertions.

To add your own contract, copy the showcase directory, keep `apiVersion: v3.2.0`, adjust the schema and Data Vault `customProperties`, then run `uv run odcs-control contracts lint` and `uv run odcs-control contracts compile`.

Live status: every offline check above is verified. The live sandbox path (dlt and datacontract-cli against BigQuery under Python 3.15) is not claimed verified until the first recorded `make up && demo-pass && demo-fail && down` run.

### Stage 3: production-style environments

OpenTofu bootstrap creates the remote-state and GitHub identity foundations. Environment deployments create BigQuery datasets, artefact storage, service accounts and a Dataform repository. Cloud Run execution, hosted NiceGUI and Cloud SQL are later roadmap phases.

```bash
make infra-bootstrap
make infra-init ENV=dev
make infra-plan ENV=dev
make infra-apply ENV=dev
make infra-destroy ENV=dev
```

Do not run the destructive commands against a shared project without reviewing the plan. GitHub Actions workflow files still need to be added by a connection with the `workflow` permission; `docs/ci/github-actions.yml` is a ready-to-copy, credential-free pull-request workflow. Once added, deployment and scheduled workflows should remain disabled until `GCP_DEPLOY_ENABLED` is explicitly set to `true` and the required workload-identity settings are configured. See `docs/automation.md`.

## What the showcase contract demonstrates

`contracts/showcase/sandbox_retail/contract.odcs.yaml` exercises the ODCS v3.2.0 surface that governance and platform reviewers ask about:

- `enum` with `value` and `label`, `semanticType` (dimension/measure) and `synonyms`
- `deprecated: true` on a legacy field, and an AI-facing `context` block (instructions, verifiedStatements, constraints)
- `slaProperties` freshness, `metric:` quality checks (`rowCount`, `nullValues`) and a custom `sql` check
- Data Vault mapping in `customProperties` (`dvHub`, `dvSatellite`, `dvLink`, `dvRecordSource`, `dvBusinessKeys`)
- `make docs-export` renders every contract as a static HTML page, ready to publish (for example via GitHub Pages)
- Fast schema-only PR checks versus full data-quality scans:

```bash
# Fast, schema-only: suitable for every pull request
odcs-control contracts test --contract sandbox_retail --server bigquery --checks properties
# Full quality scan: run when you mean it
odcs-control contracts test --contract sandbox_retail --server bigquery
# Review-only diffing against another revision
odcs-control contracts changelog --contract retail_source --against origin/main
odcs-control contracts breaking --contract retail_source --against origin/main
```

## Sandbox to production hardening matrix

The contract pattern stays identical; only the infrastructure around it hardens.

| Area | Sandbox (this repo, as shipped) | Production hardening |
| --- | --- | --- |
| Sources | Local PostgreSQL fixture and JSON payloads | Datastream CDC, BigQuery Connector for SAP (insert-only SLT), Salesforce bulk loads; the contract gate stays the same |
| Credentials | Local ADC, no key files | Workload Identity Federation from CI; short-lived tokens only |
| OpenTofu state | Local state in the quickstart | GCS backend from `infra-bootstrap`, KMS encryption and object versioning |
| Landing tables | Created by OpenTofu, `ignore_changes = [schema]` so dlt owns evolution | Same pattern, with `sandbox_mode = false` for deletion protection |
| Drift response | Reversible local scenarios and controlled/strict/availability policies | The same policies enforced in CI and scheduled read-only alignment |
| Metadata | Static HTML catalog under `.artifacts/` | Publish the catalog (GitHub Pages) and ingest ODCS metadata into DataHub |
| CI | Credential-free pull-request checks | Ephemeral GCP end-to-end runs with always-destroy cleanup |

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

## Toolchain

The Python toolchain uses the Astral stack throughout: uv for interpreters, environments and dependencies, `uv_build` for packaging, Ruff for linting and formatting, and ty for type checking. Development tools are defined in uv's native `dependency-groups` and executed with `uv run`. Python 3.12 through 3.15 is supported; 3.15.2 is the tested baseline and unit tests also pass on 3.12.

The headless core has three direct runtime libraries: Pydantic for validated settings, PyYAML for configuration, and the official `open-data-contract-standard` model for contract parsing. The CLI uses `argparse` from the standard library. dlt and NiceGUI 4.2 remain separate extras. `make setup` installs Dataform CLI 3.2.1 from the npm manifest and datacontract-cli 1.3.0 as an isolated Python 3.15 uv tool. Upstream currently declares support through Python 3.14, so Python 3.15 is an intentional compatibility test rather than a claim of official support.

Dependabot checks Python, npm, OpenTofu, GitHub Actions, Docker and devcontainer dependencies every Monday at 06:00 UTC. It opens reviewable update pull requests but never merges them automatically. See `docs/automation.md`.

## Core commands

```bash
# Inspect configuration and contracts
odcs-control doctor
odcs-control config validate
odcs-control contracts lint
odcs-control contracts compile [--check]
odcs-control contracts export-html
odcs-control contracts test --contract retail_source --server postgres
odcs-control contracts test --contract sandbox_retail --server bigquery --checks properties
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

# Sandbox demo (Stage 2)
odcs-control sandbox run sample_data/green
odcs-control sandbox run sample_data/red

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

## Governance

- `scan`, `verify`, `lint`, `changelog` and `breaking` are read-only.
- `ingest run`, `transform run` and `pipeline run` may change data-platform state.
- OpenTofu alone owns GCP infrastructure.
- Dataform declares dlt raw tables but does not own their physical ingestion schema. OpenTofu creates quickstart landing tables from the compiled contract, then `ignore_changes = [schema]` leaves physical evolution to dlt.
- Approved ODCS contracts change through pull requests, not through inference from a successful load.

See `docs/` for the operating model and `docs/adr/` for significant decisions.

## Licence

MIT
