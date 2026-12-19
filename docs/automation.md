# Automation specification

The GitHub integration used for the initial repository build did not have permission to create `.github/workflows/*`. The following automation is specified for the follow-up implementation and is not represented as active CI.

## Pull requests

Use `make setup` so CI installs the same isolated Python 3.14 datacontract tool and Dataform CLI. Run Python lint, formatting, ty and unit tests through uv; ODCS lint and compatibility checks; Postgres integration and scenario tests; Dataform compilation; Terraform formatting and validation; and NiceGUI import and page-response checks. Record the local performance smoke test as an artefact without applying a timing gate until representative CI baselines exist.

## Development deployment

After main-branch changes and explicit enablement, authenticate with workload identity, apply the reviewed development Terraform configuration, configure Dataform and ODCS project names, run the pipeline, verify all contracts and upload run evidence.

## Ephemeral end-to-end tests

Create run-suffixed infrastructure, execute the happy path and scenarios, upload evidence and destroy resources in an always-running cleanup step.

## Scheduled alignment

Run read-only drift scans and contract verification. Upload evidence and create drift issues without modifying contracts or warehouse objects.

The workflow files must be added by a GitHub connection or user with the `workflow` permission before these checks can run in GitHub Actions.
