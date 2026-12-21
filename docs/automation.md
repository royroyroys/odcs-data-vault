# Automation

This page describes which automation is active today, which workflow is ready to copy, and which cloud jobs are still designs.

## Current status

Dependabot is active. GitHub Actions workflows are not yet active in the repository.

`docs/ci/github-actions.yml` is a ready-to-copy workflow that needs no credentials. Add it as `.github/workflows/ci.yml` using an account with the `workflow` permission. It requires no secrets, GCP authentication, or cloud state.

## Credential-free pull-request workflow

The supplied workflow installs the pinned Python, dbt-oss, and OpenTofu tools, then runs:

- `make check`: Ruff lint and format, ty, unit tests, and the [real DuckDB E2E test](../tests/integration/test_duckdb.py). It checks a green build, an unchanged replay, one changed loyalty tier, strict schema rejection, invalid ERP and CRM exports, a red landing failure with unchanged vault and mart contents, and quarantine on an unknown SKU. A missing executable or setup failure fails CI.
- ODCS lint, compiled-artefact freshness, and pull-request compatibility checks.
- PostgreSQL integration scenarios, POS SQL and JSON snapshot parity, the checkout-to-DuckDB pipeline, post-revert checks, and source contract tests using a temporary service container.
- Credential-free dbt parse and compile for DuckDB and BigQuery, including both feed projections.
- OpenTofu formatting, backend-free initialisation, and validation for every runnable root.

NiceGUI browser checks and live GCP execution remain separate checks. The supplied workflow does not currently include those steps.

## Dependency updates

Dependabot runs weekly. It covers uv project dependencies, `tooling/requirements.txt`, GitHub Actions, the OpenTofu bootstrap and both environment roots, the development Dockerfile, and devcontainer features. GitHub calls the OpenTofu ecosystem `terraform`. The configuration updates Terraform-compatible provider declarations and lockfiles.

Update pull requests need review and testing. There is no automatic merge, deployment, contract modification, or warehouse mutation. Fully resolved Python lockfiles remain a separate follow-up.

## Proposed cloud automation

These jobs are designs. They are not active workflows:

- **Development deployment:** after explicit enablement, authenticate with workload identity, apply the reviewed OpenTofu plan, run the pipeline and verification, and upload evidence.
- **Ephemeral end-to-end tests:** create run-suffixed infrastructure, exercise green and red paths, upload evidence, and always destroy the resources.
- **Scheduled alignment:** run read-only drift scans and contract verification, upload evidence, and open drift issues. These jobs leave contracts and warehouse objects unchanged.

Keep cloud jobs disabled until `GCP_DEPLOY_ENABLED=true` and the required workload-identity settings have been reviewed and tested. See [operations](operations.md) for the read-only command sequence.
