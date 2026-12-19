ENV ?= local
POLICY ?= controlled
UV_RUN ?= uv run
DATAFORM ?= $(CURDIR)/node_modules/.bin/dataform

.PHONY: help setup source-up source-down source-reset check test test-integration test-e2e performance demo ui \
	infra-bootstrap infra-init infra-plan infra-apply infra-destroy

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "%-22s %s\n", $$1, $$2}'

setup: ## Install Python, contract and Dataform development tools
	uv sync --all-extras
	uv tool install --force --python 3.14 --constraints tooling/requirements.txt "datacontract-cli[bigquery,postgres]"
	npm install --no-package-lock

source-up: ## Start the synthetic PostgreSQL source
	docker compose up -d --wait postgres

source-down: ## Stop the local source database
	docker compose down

source-reset: ## Restore the source fixture and remove scenario changes
	$(UV_RUN) odcs-control scenarios reset

check: ## Run static checks and read-only configuration checks
	uv run ruff check .
	uv run ruff format --check .
	uv run ty check
	uv run odcs-control config validate
	uv run odcs-control contracts lint
	cd dataform && $(DATAFORM) compile
	terraform -chdir=terraform/environments/dev fmt -check -recursive

test: ## Run unit tests
	uv run pytest tests/unit

test-integration: ## Run tests against the local PostgreSQL fixture
	uv run pytest tests/integration -m integration

test-e2e: ## Run tests against an existing GCP environment
	ODCS_RUN_GCP_E2E=true ODCS_GCP_ENV=$(ENV) uv run pytest tests/e2e -m gcp

performance: ## Record local control-plane performance evidence
	$(UV_RUN) odcs-control performance run

demo: ## Run the complete pipeline against the selected environment
	$(UV_RUN) odcs-control --env $(ENV) pipeline run retail_postgres --policy $(POLICY)

ui: ## Start NiceGUI against the selected environment
	$(UV_RUN) odcs-control --env $(ENV) ui serve --port 8080

infra-bootstrap: ## Provision remote state and GitHub identity foundations
	terraform -chdir=terraform/bootstrap init
	terraform -chdir=terraform/bootstrap apply

infra-init: ## Initialise the selected Terraform environment
	terraform -chdir=terraform/environments/$(ENV) init

infra-plan: ## Plan the selected Terraform environment
	terraform -chdir=terraform/environments/$(ENV) plan -out=$(ENV).tfplan

infra-apply: ## Apply a previously reviewed Terraform plan
	terraform -chdir=terraform/environments/$(ENV) apply $(ENV).tfplan

infra-destroy: ## Destroy the selected environment after review
	terraform -chdir=terraform/environments/$(ENV) destroy
