ENV ?= local
POLICY ?= controlled
UV_RUN ?= uv run
DATAFORM ?= $(CURDIR)/node_modules/.bin/dataform
TOFU ?= tofu

.PHONY: help setup source-up source-down source-reset check test test-integration preview demo ui \
	up down demo-pass demo-fail docs-export \
	infra-bootstrap infra-init infra-plan infra-apply infra-destroy

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "%-22s %s\n", $$1, $$2}'

setup: ## Install Python, contract and Dataform development tools
	uv sync --all-extras
	uv tool install --force --python 3.15 --constraints tooling/requirements.txt "datacontract-cli[bigquery,postgres]"
	npm install --no-package-lock

source-up: ## Start the synthetic PostgreSQL source
	docker compose up -d --wait postgres

source-down: ## Stop the local source database
	docker compose down

source-reset: ## Restore the source fixture and remove scenario changes
	$(UV_RUN) odcs-control scenarios reset

check: ## Run all offline linters, type checks, unit tests and compilation
	uv run ruff check .
	uv run ruff format --check .
	uv run ty check
	uv run odcs-control config validate
	uv run odcs-control contracts lint
	uv run odcs-control contracts compile --check
	uv run pytest tests/unit
	cd dataform && $(DATAFORM) compile
	$(TOFU) -chdir=terraform/environments/dev fmt -check -recursive
	$(TOFU) -chdir=terraform/examples/quickstart init -backend=false -input=false
	$(TOFU) -chdir=terraform/examples/quickstart validate

test: ## Run unit tests
	uv run pytest tests/unit

test-integration: ## Run tests against the local PostgreSQL fixture
	uv run pytest tests/integration -m integration

preview: ## Compare sample batches and see the vault plan without Docker or GCP
	@$(UV_RUN) --no-dev odcs-control sandbox preview

demo: ## Run the complete pipeline against the selected environment
	$(UV_RUN) odcs-control --env $(ENV) pipeline run retail_postgres --policy $(POLICY)

ui: ## Try the interactive preview and inspect local runs at http://127.0.0.1:8080
	$(UV_RUN) --no-dev --extra ui odcs-control --env $(ENV) ui serve --port 8080

up: ## Compile contracts and create the sandbox GCP environment (uses your ADC)
	uv run odcs-control contracts compile
	TF_VAR_project_id="$(GCP_PROJECT)" $(TOFU) -chdir=terraform/examples/quickstart init
	TF_VAR_project_id="$(GCP_PROJECT)" $(TOFU) -chdir=terraform/examples/quickstart apply

down: ## Destroy the sandbox GCP environment
	TF_VAR_project_id="$(GCP_PROJECT)" $(TOFU) -chdir=terraform/examples/quickstart destroy

docs-export: ## Export all contracts as a static HTML catalog under .artifacts/
	$(UV_RUN) odcs-control contracts export-html

demo-pass: ## Load valid samples, pass the contract gate and build the vault
	$(UV_RUN) odcs-control sandbox run sample_data/green

demo-fail: ## Show a contract breach halting the pipeline before Dataform
	@if $(UV_RUN) odcs-control sandbox run sample_data/red; then \
		echo "ERROR: the red path unexpectedly passed the contract gate"; \
		exit 1; \
	else \
		echo "Contract gate halted the pipeline before Dataform, as expected."; \
	fi

infra-bootstrap: ## Provision remote state and GitHub identity foundations
	$(TOFU) -chdir=terraform/bootstrap init
	$(TOFU) -chdir=terraform/bootstrap apply

infra-init: ## Initialise the selected OpenTofu environment
	$(TOFU) -chdir=terraform/environments/$(ENV) init

infra-plan: ## Plan the selected OpenTofu environment
	$(TOFU) -chdir=terraform/environments/$(ENV) plan -out=$(ENV).tfplan

infra-apply: ## Apply a previously reviewed OpenTofu plan
	$(TOFU) -chdir=terraform/environments/$(ENV) apply $(ENV).tfplan

infra-destroy: ## Destroy the selected environment after review
	$(TOFU) -chdir=terraform/environments/$(ENV) destroy
