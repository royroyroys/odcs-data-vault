# Automation specification

The GitHub integration used for the initial repository build did not have permission to create `.github/workflows/*`. The following CI and deployment automation is specified for the follow-up implementation and is not represented as active CI. Dependabot is configured separately and does not require workflow permission.

## Pull requests

Use `make setup` so CI installs the same isolated Python 3.15 datacontract compatibility-test tool and repository-local Dataform CLI. Upstream's declared datacontract support currently ends at Python 3.14, so CI failures on 3.15 must be reported as compatibility findings rather than hidden with an automatic downgrade. Run Python lint, formatting, ty and unit tests through uv; ODCS lint and compatibility checks; Postgres integration and scenario tests; Dataform compilation; OpenTofu formatting and validation; and NiceGUI import and page-response checks. Record the local performance smoke test as an artefact without applying a timing gate until representative CI baselines exist.

## Dependency updates

Dependabot checks for updates every Monday at 06:00 UTC. Coverage includes uv project dependencies, the isolated datacontract-cli requirement in `tooling/requirements.txt`, the npm manifest, GitHub Actions, OpenTofu bootstrap and both environment roots, the development Dockerfile and devcontainer features. GitHub's configuration still names this ecosystem `terraform`; it updates the provider declarations and lockfiles consumed by OpenTofu. Lockfile-based Python and npm transitive updates remain part of the separate lockfile follow-up.

Update pull requests must be reviewed and tested before merging. There is no automatic merging, deployment, contract modification or warehouse mutation. The expanded schedule becomes active when `.github/dependabot.yml` reaches the default branch; the existing default-branch configuration remains in effect until then.

## Development deployment

After main-branch changes and explicit enablement, authenticate with workload identity, apply the reviewed development OpenTofu configuration, configure Dataform and ODCS project names, run the pipeline, verify all contracts and upload run evidence.

## Ephemeral end-to-end tests

Create run-suffixed infrastructure, execute the happy path and scenarios, upload evidence and destroy resources in an always-running cleanup step.

## Scheduled alignment

Run read-only drift scans and contract verification. Upload evidence and create drift issues without modifying contracts or warehouse objects.

The workflow files must be added by a GitHub connection or user with the `workflow` permission before these checks can run in GitHub Actions.

## Credential-free CI workflow

`docs/ci/github-actions.yml` is a ready-to-copy workflow implementing the pull-request checks above: contract lint, compiled-artefact freshness, Ruff, ty, unit tests, Dataform compile, and OpenTofu fmt/init/validate across every root. It is fully credential-free: no secrets, no GCP authentication, no cloud state. Copy it to `.github/workflows/ci.yml` in a regular commit (an account with the `workflow` permission) to activate it.
