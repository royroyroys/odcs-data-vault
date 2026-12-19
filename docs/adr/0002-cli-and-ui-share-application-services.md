# ADR 0002: CLI and UI share application services

## Status

Accepted

## Decision

An argparse-based CLI and NiceGUI call the same Python application use cases. The CLI uses the standard library to keep the headless control plane small and fast to start. NiceGUI does not shell out to the CLI and is not required by ingestion or CI.

## Consequences

Automation and interactive demonstrations produce equivalent results and evidence. UI work can proceed independently after the headless vertical slice is stable.
