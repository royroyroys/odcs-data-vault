# ADR 0002: CLI and UI share application services

## Status

Accepted

## Decision

The argparse CLI and the NiceGUI app call the same Python application use cases. Using the standard library for the CLI keeps the headless control plane small and quick to start. Ingestion and CI run without the UI.

## Consequences

Automation and interactive demos produce the same results and evidence. UI work can proceed separately once the headless core is stable. The workbench gives each browser session a disposable copy of the repository and DuckDB file, so an interactive approval uses the same compiler and gates without changing reviewed contracts or CLI state.
