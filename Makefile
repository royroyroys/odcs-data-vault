ENV ?= local
POLICY ?= controlled
UV_RUN ?= uv run
TOFU ?= tofu
GCP_LOCATION ?= US
DUCKDB_PATH ?= .artifacts/warehouse.duckdb
export PATH := $(shell uv tool dir --bin):$(PATH)
export DUCKDB_PATH GCP_LOCATION
export RUNTIME__DLTHUB_TELEMETRY := false
export RUNTIME__LOG_LEVEL := WARNING
export DBT_SEND_ANONYMOUS_USAGE_STATS := false
QUICKSTART = TF_VAR_project_id="$(GCP_PROJECT)" TF_VAR_region="$(GCP_LOCATION)" $(TOFU) -chdir=terraform/examples/quickstart

.PHONY: help setup source-up source-down source-reset check test test-integration preview demo ui inspect demo-quarantine \
	setup-gcp gcp-up gcp-down gcp-demo-pass gcp-demo-fail demo-pass demo-postgres demo-fail demo-reset docs-export \
	infra-bootstrap infra-init infra-plan infra-apply infra-destroy

help:
	@awk -F ':.*## ' 'function group(title, targets,    n,i,names) { \
		print title; n = split(targets, names, " "); \
		for (i = 1; i <= n; i++) printf "  %-20s %s\n", names[i], help[names[i]]; print "" \
	} /^[a-zA-Z_-]+:.*## / { help[$$1] = $$2 } END { \
		group("Start Here (Play Locally)", "setup demo-pass inspect demo-fail demo-quarantine ui demo-reset"); \
		group("Docs & Verification", "preview docs-export test check test-integration"); \
		group("Optional Infrastructure (Docker Postgres & GCP BigQuery)", \
			"source-up demo-postgres demo source-down setup-gcp gcp-up gcp-demo-pass gcp-demo-fail gcp-down"); \
		group("Maintenance", "source-reset infra-bootstrap infra-init infra-plan infra-apply infra-destroy"); \
	}' $(MAKEFILE_LIST)

setup: ## Install local Python, contract and Apache-2.0 dbt tools
	uv sync --extra pipeline --extra ui
	uv tool install --force --python 3.14 --constraints tooling/requirements.txt "datacontract-cli[duckdb,postgres]"
	uv tool install --force --python 3.15 --constraints tooling/requirements.txt dbt-oss
	dbt --version

setup-gcp: ## Add the optional BigQuery clients after make setup
	uv sync --all-extras
	uv tool install --force --python 3.14 --constraints tooling/requirements.txt "datacontract-cli[duckdb,postgres,bigquery]"

source-up: ## Start the synthetic PostgreSQL source
	docker compose up -d --wait postgres

source-down: ## Stop the local source database
	docker compose down

source-reset: ## Restore the source fixture and remove scenario changes
	$(UV_RUN) odcs-control scenarios reset

check: ## Check code, contracts, DuckDB E2E, both dbt targets and OpenTofu without cloud credentials
	uv run ruff check .
	uv run ruff format --check .
	uv run ty check
	uv run odcs-control config validate
	uv run odcs-control contracts lint
	uv run odcs-control contracts compile --check
	$(MAKE) test
	cd dbt && for target in duckdb bigquery; do \
		dbt parse --target $$target && dbt compile --target $$target && \
		dbt compile --target $$target --vars '{"curated":true}' || exit 1; \
	done
	$(TOFU) -chdir=terraform fmt -check -recursive
	for dir in bootstrap environments/dev environments/ephemeral examples/quickstart; do \
		$(TOFU) -chdir=terraform/$$dir init -backend=false -input=false && \
		$(TOFU) -chdir=terraform/$$dir validate || exit 1; \
	done

test: ## Run unit tests and the credential-free DuckDB pipeline
	$(UV_RUN) --extra pipeline pytest tests/unit tests/integration/test_duckdb.py

test-integration: ## Run tests against the local PostgreSQL fixture
	$(UV_RUN) --extra pipeline pytest tests/integration -m integration

preview: ## Compare sample batches and see the vault plan without Docker or GCP
	@$(UV_RUN) --no-dev odcs-control sandbox preview

demo: ## Standalone PostgreSQL DDL exercise: build customer_orders
	$(UV_RUN) --extra pipeline odcs-control --env $(ENV) pipeline run retail_postgres --policy $(POLICY)

ui: ## Open the guided contract workbench at http://127.0.0.1:8080
	$(UV_RUN) --no-dev --extra ui odcs-control --env $(ENV) ui serve --port 8080

gcp-up: ## Compile contracts and provision the optional BigQuery sandbox using ADC
	uv run odcs-control contracts compile
	$(QUICKSTART) init
	$(QUICKSTART) apply

gcp-down: ## Destroy the sandbox GCP environment
	$(QUICKSTART) destroy

docs-export: ## Build the visual homepage and technical HTML catalogue under .artifacts/
	$(UV_RUN) odcs-control contracts export-html

demo-pass: ## Load six feeds, check Landing and build the margin Consumer Mart
	$(UV_RUN) odcs-control contracts compile
	$(UV_RUN) --extra pipeline odcs-control sandbox run sample_data/green

inspect: ## Read Landing counts, drift evidence and margin totals without SQL
	@$(UV_RUN) --extra pipeline odcs-control sandbox inspect

demo-quarantine: ## Build an isolated mart with a missing cost (expected non-zero)
	@$(UV_RUN) --extra pipeline odcs-control sandbox quarantine

demo-postgres: ## Use local PostgreSQL for the store feeds alongside REST, CSV and NDJSON
	$(UV_RUN) odcs-control contracts compile
	$(UV_RUN) --extra pipeline odcs-control sandbox run sample_data/green --postgres

demo-fail: ## Reject an invalid batch before dbt (expected non-zero)
	$(UV_RUN) --extra pipeline odcs-control sandbox run sample_data/red

demo-reset: ## Delete only the local DuckDB database and its write-ahead log
	@case "$$DUCKDB_PATH" in *.duckdb) rm -f -- "$$DUCKDB_PATH" "$$DUCKDB_PATH.wal";; \
		*) echo "Expected DUCKDB_PATH to end in .duckdb"; exit 1;; esac

gcp-demo-pass: ## Run the green showcase on BigQuery
	$(UV_RUN) odcs-control contracts compile
	$(UV_RUN) --extra pipeline --extra bigquery odcs-control sandbox run sample_data/green --target bigquery

gcp-demo-fail: ## Run the red showcase on BigQuery (expected non-zero)
	$(UV_RUN) odcs-control contracts compile
	$(UV_RUN) --extra pipeline --extra bigquery odcs-control sandbox run sample_data/red --target bigquery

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
