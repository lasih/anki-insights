# Version 2.0.0

The package now includes vocabulary insights, offline dashboards, study planning, and repeatable English/Mandarin profiles. The original deduplication algorithm remains compatible.

CLI defaults now favor previews: use `dedup --tag-duplicates` to tag, and `invert --apply` / `prune --apply` to mutate notes. Python configuration defaults are preserved. Japanese and Vietnamese installations use optional extras.

See [migration notes](docs/migration.md) for cache semantics, snapshot limitations, and detailed compatibility changes.
