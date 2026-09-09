# Changelog

## 2.0.0

- Introduce offline HTML/JSON deck insights, vocabulary comparison, exact-text groups, and language-specific note quality checks.
- Add vocabulary study plans and saved TOML report profiles.
- Support validated JSON snapshots, headered CSV/TSV, and plain-text inputs.
- Redesign the CLI with diagnostics, deck/model discovery, snapshots, and explicit mutation options.
- Preserve the original deduplication algorithm and result/CSV contracts, with frozen regression fixtures.
- Add Mandarin-aware length counting, pruning snapshots, inversion previews, and creation journals.
- Retry AnkiConnect reads without replaying uncertain writes; batch note reads and preserve requested order.
- Load language dependencies lazily and separate Japanese/Vietnamese installation extras.
- Validate and atomically persist token caches; explain fallback NLP behavior.
- Expand automated tests, typing, packaging validation, and documentation.

## 1.0.0

Initial deduplication, inversion, and language-tokenizer toolkit.
