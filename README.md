# ODCS Data Vault

A reference implementation of contract-governed delivery from PostgreSQL or JSON samples into a BigQuery Data Vault. It uses ODCS 3.2.0, datacontract-cli, dlt, Dataform, OpenTofu and NiceGUI.

The reviewed ODCS contract defines the agreement. dlt's schema contract controls how a load responds to physical change. Neither silently regenerates the other.

## How the pieces fit

```mermaid
flowchart LR
    subgraph control["Control plane"]
        contracts["Reviewed ODCS contracts"]
        cli["odcs-control<br/>lint, compile, drift, verify"]
        tofu["OpenTofu<br/>datasets, tables, identities"]
        contracts --> cli --> tofu
    end

    subgraph data["Data plane"]
        source["PostgreSQL fixture<br/>or JSON payloads"]
        dlt["dlt<br/>append-only landing"]
        landing["BigQuery landing"]
        df["Dataform<br/>Data Vault and mart"]
        verify["datacontract-cli<br/>contract verification"]
        source --> dlt --> landing --> df --> verify
    end

    contracts -. "compiled metadata and tfvars" .-> tofu
    contracts -. "gate before transformation" .-> verify
    tofu -. "creates" .-> landing
```

The CLI coordinates these steps. NiceGUI is an optional interface to the same application services and run evidence, not an ingestion or CI dependency.

## 1. Local preview, without GCP

Prerequisites: Python 3.12 to 3.15, uv 0.14.x, Docker, Node.js 26.15.1 LTS and OpenTofu 1.13.12. Python 3.15.2 is the tested baseline. A devcontainer is also provided.

```bash
make setup
cp .env.example .env
set -a; . ./.env; set +a
make source-up
uv run odcs-control drift scan retail_postgres
uv run odcs-control scenarios run additive-attribute --policy controlled
make docs-export  # HTML catalog under .artifacts/contract-catalog/
make ui           # optional dashboard at http://127.0.0.1:8080
```

The scenarios are reversible and include additive columns, incompatible types, removed attributes and business-key changes. Run `uv run odcs-control scenarios list` for the current list.

`make check` runs the credential-free checks: Ruff, ty, unit tests, contract lint, compiled-artefact freshness, Dataform compilation and OpenTofu validation. See [local development](docs/local-development.md) and the [demo guide](docs/demo-guide.md).

## 2. Disposable GCP sandbox

**Verification status:** the offline checks pass, but the complete live GCP path has not yet been proven. The first recorded `make up`, green/red demo and cleanup run is still required.

Use a project where you can create and destroy resources. Authenticate with `gcloud auth application-default login`, then run:

```bash
export GCP_PROJECT=your-gcp-project
cp terraform/examples/quickstart/terraform.tfvars.example terraform/examples/quickstart/terraform.tfvars
# Set project_id in terraform.tfvars to the same project.
make up         # Compile contracts, then initialise and apply the quickstart.
make demo-pass  # Append valid samples, pass the contract gate and build the vault.
make demo-fail  # Append invalid samples; the gate stops before Dataform.
make down       # Destroy resources created by the quickstart.
```

The sandbox runner writes an ADC-based Dataform credential file to a gitignored path, updates the local project settings and runs only the generated sandbox actions. `GCP_LOCATION`, `DATASET_PREFIX` and `ENV` override their documented defaults.

Landing is append-only and the vault is incremental. Re-run `demo-pass`, or change a field in `sample_data/green/customers.json` first, to inspect satellite history.

See [GCP deployment](docs/gcp-deployment.md) for ownership, configuration restoration and the production-hardening path.

## 3. Persistent environments

The bootstrap and environment roots create remote-state and workload-identity foundations, BigQuery datasets, artefact storage, service accounts and a Dataform repository. Cloud Run execution, hosted NiceGUI and Cloud SQL remain roadmap items.

Use the [deployment guide](docs/gcp-deployment.md) for bootstrap and development commands. Deployment and scheduled automation must remain disabled until workload identity and the relevant enablement variables have been reviewed and tested.

## What the showcase contract demonstrates

`contracts/showcase/sandbox_retail/contract.odcs.yaml` includes:

- Enum values and labels, semantic types, synonyms and a deprecated field.
- AI-facing context, service-level properties, metric quality checks and custom SQL.
- Data Vault mappings for hubs, satellites, links, record sources and business keys.
- Deterministic compilation into committed Dataform metadata and gitignored quickstart tfvars.

`make docs-export` renders all three registered contracts as static HTML. [Contract governance](docs/contract-governance.md) covers change review, compatibility checks and property-only versus full contract tests.

## Drift and ownership

| Policy | Behaviour |
| --- | --- |
| `controlled` | Allows additive landing columns for review; freezes tables and data types. |
| `strict` | Freezes additive and incompatible physical changes. |
| `availability` | Discards uncontracted values; freezes tables and data types. |

Source metadata inspection also detects dropped contracted fields. Business-key changes always require architectural review. See [drift policies](docs/drift-policies.md).

OpenTofu owns infrastructure. Dataform owns transformations and explicit projections. Quickstart landing tables leave physical schema evolution to dlt through `ignore_changes = [schema]`. Read-only alignment never edits contracts or warehouse objects.

## Repository guide

| Path | Purpose |
| --- | --- |
| `contracts/` | Curated source and product contracts, plus the portable sandbox contract |
| `config/` | Environments, pipeline selection and drift policies |
| `src/odcs_control/` | CLI, application services, domain logic and adapters |
| `dataform/` | Curated models, generated sandbox models and assertions |
| `terraform/` | Bootstrap, reusable modules, environments and quickstart |
| `fixtures/`, `sample_data/`, `scenarios/` | Synthetic source data, demo payloads and reversible drift |
| `docs/` | Operating guides, automation specification and architecture decisions |

Use `make help` or `uv run odcs-control --help` for the full command reference.

## Toolchain and automation

See [local development](docs/local-development.md) for the pinned Astral, Python, NiceGUI, Node.js, Dataform, datacontract-cli and OpenTofu baselines. datacontract-cli 1.3.0 declares support through Python 3.14, so it runs here in an isolated Python 3.15 compatibility-test environment.

Dependabot actively checks the configured Python, npm, OpenTofu, Docker and devcontainer dependencies every Monday at 06:00 UTC. It never auto-merges. GitHub Actions is not yet active; [automation](docs/automation.md) explains the ready-to-copy credential-free workflow and the proposed cloud jobs.

## Licence

MIT
