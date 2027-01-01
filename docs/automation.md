# Automation

Which automation runs today, which workflow is ready to copy and which cloud jobs are still designs.

## Current status

Dependabot is active. The repository has no active GitHub Actions workflows yet.

[`docs/ci/github-actions.yml`](ci/github-actions.yml) is a ready-to-copy workflow. Add it as `.github/workflows/ci.yml` from an account with the `workflow` permission. It needs no secrets, GCP authentication or cloud state.

## Credential-free pull-request workflow

The workflow installs the pinned Python, dbt-oss and OpenTofu tools, then runs:

- `make check`: Ruff lint and format, ty, unit tests and the [real DuckDB end-to-end test](../tests/integration/test_duckdb.py). The test covers a green build, an unchanged replay, one changed loyalty tier, strict schema rejection, invalid ERP and CRM exports, a red Landing failure that leaves the vault and mart unchanged, and quarantine on an unknown SKU. A missing executable or setup failure fails CI.
- ODCS lint, a check that compiled artefacts are up to date and pull-request compatibility checks.
- PostgreSQL integration scenarios, POS SQL and JSON snapshot parity, the checkout-to-DuckDB pipeline, post-revert checks and source contract tests, using a temporary service container.
- Credential-free dbt parse and compile for DuckDB and BigQuery, including both feed projections.
- OpenTofu formatting, backend-free initialisation and validation for every runnable root.

NiceGUI browser checks and live GCP runs are not in this workflow.

## Dependency updates

Dependabot runs weekly. It covers uv project dependencies, `tooling/requirements.txt`, GitHub Actions, the OpenTofu bootstrap and both environment roots, the development Dockerfile and Dev Container features. GitHub calls the OpenTofu ecosystem `terraform`; it updates Terraform-compatible provider declarations and lockfiles.

Update pull requests need review and testing. Nothing merges, deploys, edits contracts or changes a warehouse automatically. Fully resolved Python lockfiles are a separate follow-up.

## Proposed cloud automation

These jobs are designs and do not exist as workflows yet:

- **Development deployment:** once enabled, authenticate with workload identity, apply the reviewed OpenTofu plan, run the pipeline and verification, and upload evidence.
- **Ephemeral end-to-end tests:** create run-suffixed infrastructure, exercise green and red paths, upload evidence and always destroy the resources.
- **Scheduled alignment:** run read-only drift scans and contract verification, upload evidence and open drift issues. These jobs never change contracts or warehouse objects.

Keep cloud jobs disabled until `GCP_DEPLOY_ENABLED=true` and the workload-identity settings have been reviewed and tested. See [operations](operations.md) for the read-only commands.
