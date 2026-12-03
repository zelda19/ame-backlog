# TRD

## Stack
- Language/framework: Python, Textual, SQLite; standard-library `urllib` and `json`; decimal arithmetic and integer centavos for money.
- Hosting/runtime: Native, offline-first, single-user terminal application. Steam sync is manual and requires network access.

## Architecture
The Textual UI calls local application services for library and backlog operations, purchases, sync, detection, statistics, and backup. Services use SQLite for persistence. Sync uses `urllib`/`json`; detection reads local manifests on demand. Keep these boundaries local; see [schema](05-schema.md) and [flows](04-appflow.md).

## Constraints
- Store data and configuration in their respective XDG locations. Exclude real databases, credentials, purchase lists, and backups from version control; do not put secrets in logs or backups.
- No external access without approval. The [Phase 0 report](research/2026-12-02-steam-and-vdf-evidence.md) documents the terms and daily ceiling; completeness, endpoint-specific limits, coverage, and behavior for other accounts remain uncertain.
- Keep the personal owner key session-only; never put it in the database, logs, backups, version control, screenshots, or demo.
- srctools 2.7.0 is recommended for future install detection, subject to isolated integration checks. It is not a Phase 1 dependency. Local install detection is not a substitute for unsupported Steam library access.

## Decisions and reasons
| Decision | Why | Alternatives rejected |
|---|---|---|
| SQLite and local Python application | Support the approved offline single-user design | TBD |
| Manual sync and read-only on-demand detection | Keep network and filesystem discovery user initiated | Background sync is outside v1 |
| Decimal calculation and centavos | Preserve exact monetary amounts | TBD |
| SQLite records, separate XDG preferences, and versioned JSON snapshots | Restore validates records before opening a replacement transaction and keeps a recovery snapshot; preferences are independent of library data | No raw SQLite imports or environment/config snapshots |
| Steam `GetOwnedGames` over HTTPS with a personal owner key in the `x-webapi-key` header | Adopt the method exercised in the user-reported account probe | OpenID/OAuth not selected; broader coverage and terms remain unverified |
