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

## Domain narrative: Tally & Twill Group

- Use Tally & Twill Group as the sole retailer in the current story. Keep the original fictional retailer's README, guide and ODCS metadata together in the [Example Domain #1 archive](https://github.com/royroyroys/odcs-data-vault/tree/b9dbe401f0c8843c897469598515b78316a84b07), not as a brand of the group.
- Keep names in the README, demo and deployment guides, these instructions and human-facing ODCS `description`, `context` and team metadata only.
- Digital Commerce owns online orders and the separate PostgreSQL checkout exercise. Retail Operations supplies POS via PostgreSQL or its JSON snapshot. ERP, Supply Chain & Finance supplies costs; Marketing & CX supplies loyalty data. Commercial Analytics owns `commercial_margin`. Data Platform owns the control plane and Data Vault. Group Finance and Merchandising & Planning consume `customer_orders`.
- Never hardcode brand names in `src/odcs_control/`, CLI commands or flags, OpenTofu modules, variables or prefixes, dbt generators or default dataset names. Swapping `contracts/` must not require changes to the core or infrastructure modules.
- When explaining portability, show the same control plane applying to manufacturing, logistics and financial services.

## Documentation style

- Use Australian/British spelling: artefacts, behaviour, catalogue, centres, fulfilment, initialise, licence, recognised and specialised.
- Write plain, short sentences in the active voice. Use sentence-case headings and no Oxford comma.
- State facts directly. Avoid "X, not Y" contrasts, slogans and filler; keep explicit warnings for destructive, costly or unverified steps.
- Call ODCS files "contracts". Keep each fact in one document and link to it from others.

## Commits and versions

- Use Conventional Commits: `type(scope): summary`, for example `fix(pipeline): reject invalid cursor columns`.
- Keep commits focused and pull requests small, reviewable and independently verifiable.
- Use SemVer for releases and contract versions: MAJOR for breaking changes, MINOR for compatible additions and PATCH for compatible fixes.
- State what was verified and what remains externally blocked; never claim unobserved CI, cloud or UI results.

## Safety

- Do not commit secrets or change live cloud state without explicit authorisation.
- Do not add or alter GitHub Actions workflows without workflow permission.
