# GCP deployment

## Current scope

Terraform bootstrap and environment code creates foundational state, identity, project services, service accounts, BigQuery datasets, artefact storage and a Dataform repository. It has not been applied by the repository creation process.

## Bootstrap

```bash
cp terraform/bootstrap/terraform.tfvars.example terraform/bootstrap/terraform.tfvars
# Edit the non-secret values and review the deployment roles.
terraform -chdir=terraform/bootstrap init
terraform -chdir=terraform/bootstrap plan
terraform -chdir=terraform/bootstrap apply
```

Configure the environment backend using the bootstrap outputs.

## Development environment

```bash
cp terraform/environments/dev/terraform.tfvars.example terraform/environments/dev/terraform.tfvars
# Edit values, then review the plan.
make infra-init ENV=dev
make infra-plan ENV=dev
make infra-apply ENV=dev
```

The persistent environment keeps dataset names aligned with Dataform and ODCS: `retail_raw`, `raw_vault` and `information_marts`. Ephemeral environments append a run-specific suffix.

## Required follow-up

- Apply and validate Terraform against a real project.
- Confirm dlt BigQuery authentication using workload identity or application default credentials.
- Configure the Dataform repository connection and runtime identity.
- Add the Cloud Run runner, hosted UI and scheduler.
- Add an optional hosted PostgreSQL source if the demo should be fully cloud-hosted.
- Enable deployment workflows only after their credentials and variables have been tested.
