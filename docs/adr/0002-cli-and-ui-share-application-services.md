# ADR 0002: CLI and UI share application services

## Status

Accepted

## Decision

An argparse-based CLI and NiceGUI call the same Python application use cases. The CLI uses the standard library, which keeps the headless control plane small and fast to start. NiceGUI calls those use cases directly. Ingestion and CI can run with no UI.

## Consequences

Automation and interactive demonstrations produce equivalent results and evidence. UI work can proceed independently after the headless vertical slice is stable. The contract workbench gives each browser session a disposable repository copy and DuckDB file, so an interactive approval exercises the same compiler and gates without changing reviewed contracts or CLI state.
