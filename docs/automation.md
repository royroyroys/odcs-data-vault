# Automation

## Current status

Dependabot is active. GitHub Actions workflows are not yet active in the repository.

`docs/ci/github-actions.yml` is a ready-to-copy, credential-free workflow. Add it as `.github/workflows/ci.yml` using an account with the `workflow` permission. It requires no secrets, GCP authentication or cloud state.

## Credential-free pull-request workflow

The supplied workflow installs the pinned Python, Node.js and OpenTofu tools, then runs:

- Python and npm installation, Ruff lint and format checks, ty and unit tests.
- ODCS lint, compiled-artefact freshness and pull-request compatibility checks.
- PostgreSQL integration scenarios, post-revert checks and source contract tests using a temporary service container.
- Dataform compilation.
- OpenTofu formatting, backend-free initialisation and validation for every runnable root.

NiceGUI browser checks and live GCP execution remain separate checks, not steps currently implemented by that workflow.

## Dependency updates

Dependabot runs every Monday at 06:00 UTC. It covers uv project dependencies, `tooling/requirements.txt`, npm, GitHub Actions, the OpenTofu bootstrap and both environment roots, the development Dockerfile and devcontainer features. GitHub calls the OpenTofu ecosystem `terraform`; the configuration updates Terraform-compatible provider declarations and lockfiles.

Update pull requests require review and testing. There is no automatic merge, deployment, contract modification or warehouse mutation. Fully resolved Python and npm lockfiles remain a separate follow-up.

## Proposed cloud automation

These jobs are designs, not active workflows:

- **Development deployment:** after explicit enablement, authenticate with workload identity, apply the reviewed OpenTofu plan, run the pipeline and verification, and upload evidence.
- **Ephemeral end-to-end tests:** create run-suffixed infrastructure, exercise green and red paths, upload evidence and always destroy the resources.
- **Scheduled alignment:** run read-only drift scans and contract verification, upload evidence and open drift issues without modifying contracts or warehouse objects.

Keep cloud jobs disabled until `GCP_DEPLOY_ENABLED=true` and the required workload-identity settings have been reviewed and tested. See [operations](operations.md) for the read-only command sequence.
