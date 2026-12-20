# Agent Instructions

## Change discipline

- Make the smallest change that satisfies the request; avoid drive-by refactors and duplicate implementations.
- Reuse existing configuration, domain models, helpers and tests before adding new ones.
- Keep public CLI, contract and generated-artefact behaviour stable unless the request explicitly changes it.
- Keep generated files, credentials and local lockfiles out of commits unless explicitly requested.

## Code standards

- Keep the headless core free of dlt, NiceGUI and other adapter dependencies.
- Follow existing typing, validation, error-handling and test patterns; run Ruff, ty and relevant tests.
- ODCS remains standards-compliant and human-reviewed; tool-specific runtime configuration is projected, not embedded.
- Update documentation and contract changelogs with behavioural changes; remove outdated content rather than duplicating it.

## Domain narrative

- Use Patchwork Co., a fictional omnichannel clothing retailer, as Example Domain #1 in README, guides and ODCS description, context and team metadata.
- Digital Commerce owns the PostgreSQL checkout source, Data Platform owns the control plane and Data Vault, and Finance & Merchandising consume `customer_orders`.
- Never hardcode `patchwork` in core source, CLI commands or flags, OpenTofu modules or variables, generator logic, or default dataset names. Swapping `contracts/` must be enough to change domains.
- When explaining portability, show the same control plane applying to manufacturing, logistics and financial services.
- Use Australian/British spelling: artefacts, behaviour, initialise, recognised, specialised, fulfilment and licence.

## Commits and versions

- Use Conventional Commits: `type(scope): summary`, for example `fix(pipeline): reject invalid cursor columns`.
- Keep commits focused and pull requests small, reviewable and independently verifiable.
- Use SemVer for releases and contract versions: MAJOR for breaking changes, MINOR for compatible additions and PATCH for compatible fixes.
- State what was verified and what remains externally blocked; never claim unobserved CI, cloud or UI results.

## Safety

- Do not commit secrets or change live cloud state without explicit authorisation.
- Do not add or alter GitHub Actions workflows without workflow permission.
