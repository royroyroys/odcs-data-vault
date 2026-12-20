# ODCS Data Vault

A reference implementation of contract-governed delivery from PostgreSQL or JSON samples into a BigQuery Data Vault. It uses ODCS 3.2.0, datacontract-cli, dlt, Dataform, OpenTofu and NiceGUI.

**Invariant:** the reviewed ODCS contract defines the agreement, `dlt` enforces runtime drift behavior, and neither silently regenerates the other.

## The example domain: Patchwork Co.

Patchwork Co. is a fictional omnichannel clothing retailer that makes the showcase easy to read. Digital Commerce ships frequent PostgreSQL checkout changes, while Data Platform protects the BigQuery Data Vault used by Finance & Merchandising. The platform itself is domain-agnostic: replace `contracts/` and the same control plane applies without changing `odcs-control`, OpenTofu or Dataform generator logic.

| Capability in this repo | Clothing retail (showcase) | Manufacturing | Logistics | Financial services |
| --- | --- | --- | --- | --- |
| **Core Hubs & Links** | `customer`, `order` | `plant`, `work_order`, `part` | `consignment`, `facility`, `carrier` | `party`, `account`, `transaction` |
| **Satellite history** | Loyalty tier and contact-detail changes | BOM and tolerance revisions | Routing and status checkpoints | KYC and credit-limit changes |
| **Controlled additive drift** | Checkout adds nullable `loyalty_tier` | ERP adds `batch_grade` | Scanner adds `handling_code` | Core banking adds `channel_ref` |
| **Contract gate (`demo-fail`)** | Unlisted `order_status` or negative total | Invalid defect code or negative yield | Unknown scan event or missing weight | Unlisted currency or broken ledger sign |

## How the pieces fit

```mermaid
flowchart LR
    subgraph control["Control plane"]
        contracts["Reviewed ODCS 3.2.0 contracts"]
        cli["odcs-control<br/>lint · compile · drift · verify"]
        tofu["OpenTofu<br/>datasets, tables, identities"]
        contracts --> cli
        cli -->|"tfvars"| tofu
    end

    subgraph data["Data plane"]
        source["PostgreSQL fixture<br/>or JSON payloads"]
        dlt["dlt<br/>append-only landing"]
        landing["BigQuery landing"]
        raw_gate{"Contract gate<br/>datacontract-cli"}
        halt["Halt before<br/>Dataform"]
        df["Dataform<br/>Data Vault & mart"]
        prod_verify["Consumer contract<br/>verification"]

        source --> dlt --> landing --> raw_gate
        raw_gate -->|"pass"| df --> prod_verify
        raw_gate -->|"fail"| halt
    end

    tofu -. "creates" .-> landing
    cli -. "contracts.json" .-> df
    cli -. "one-way resource hints" .-> dlt
    contracts -. "enforces" .-> raw_gate
    contracts -. "enforces" .-> prod_verify
```

The CLI coordinates these steps. NiceGUI is an optional interface to the same application services and run evidence, not an ingestion or CI dependency.

## 1. Local preview, without GCP

Use the devcontainer, or install the [documented prerequisites](docs/local-development.md#prerequisites).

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

![The NiceGUI dashboard showing registered contracts and recent local runs](docs/assets/dashboard.svg)

## 2. Disposable GCP sandbox

**Verification status:** the offline checks pass, but the complete live GCP path has not yet been proven. The first recorded `make up`, green/red demo and cleanup run is still required.

Use a project where you can create and destroy resources. Authenticate with `gcloud auth application-default login`, then run:

```bash
export GCP_PROJECT=your-gcp-project
make up         # Compile contracts, then initialise and apply the quickstart.
make demo-pass  # Append valid samples, pass the contract gate and build the vault.
make demo-fail  # Append invalid samples; the gate stops before Dataform.
make down       # Destroy resources created by the quickstart.
```

The quickstart creates only BigQuery resources. Its small synthetic runs are designed to fit within [BigQuery's monthly free usage allowances](https://cloud.google.com/bigquery/pricing#free-usage-tier), but these are not a spending cap, so set a budget alert first.

The sandbox runner writes an ADC-based Dataform credential file to a gitignored path, updates the local project settings and runs only the generated sandbox actions. `GCP_LOCATION`, `DATASET_PREFIX` and `ENV` override their documented defaults. Copy `terraform.tfvars.example` only for optional infrastructure overrides.

Landing is append-only and the vault is incremental. Re-run `demo-pass`, or change a field in `sample_data/green/customers.json` first, to inspect satellite history.

See [GCP deployment](docs/gcp-deployment.md) for ownership, configuration restoration and the production-hardening path.

## 3. Persistent environments

The bootstrap and environment roots create remote-state and workload-identity foundations, BigQuery datasets, artefact storage, service accounts and a Dataform repository. Cloud Run execution, hosted NiceGUI and Cloud SQL remain roadmap items.

Use the [deployment guide](docs/gcp-deployment.md) for bootstrap and development commands. Deployment and scheduled automation must remain disabled until workload identity and the relevant enablement variables have been reviewed and tested.

## What the showcase contract demonstrates

`contracts/showcase/sandbox_retail/contract.odcs.yaml` includes:

- Enum values and labels, semantic types, synonyms and a deprecated field.
- AI-facing context, service-level properties, metric quality checks and custom SQL.
- Namespaced ingestion and Data Vault mappings, with ODCS primary keys and frozen business-key types.
- Deterministic projection into dlt runtime hints and compilation into Dataform metadata and quickstart tfvars.

`make docs-export` renders all three registered contracts as static HTML. [Contract governance](docs/contract-governance.md) covers change review, compatibility checks and property-only versus full contract tests.

## Drift and ownership

| Policy | Behaviour |
| --- | --- |
| `controlled` | Allows additive landing columns for review; freezes tables and data types. |
| `strict` | Freezes additive and incompatible physical changes. |
| `availability` | Discards uncontracted values; freezes tables and data types. |

Each ingestible ODCS schema object names its central policy through `ingestion.driftPolicy`. The curated pipeline's `--policy` option must confirm that reviewed choice; drift scenarios still use it to select the policy being evaluated. Source metadata inspection also detects dropped contracted fields, and business-key changes always require architectural review. See [drift policies](docs/drift-policies.md).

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

Use `make help` or `uv run odcs-control --help` for the full command reference. See [automation](docs/automation.md) for CI and dependency updates.

## Licence

MIT
