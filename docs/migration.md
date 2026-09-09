# Migrating to version 2

## Preserved deduplication contract

`Deduplicator(tokenizer, front_field).analyze(notes, initial_seen)` retains input order, empty-field handling, the greedy union-of-vocabulary rule, and nonmutation of `initial_seen`. `dedup_texts` retains synthetic one-based IDs. Existing result attributes and CSV columns remain unchanged. The original normalization is deliberately retained for deduplication, including its handling of HTML/media; the audit's improved visible-text normalization is separate and can produce different tokens.

Regression fixtures were generated from the pre-revamp implementation. During development, 500 randomized runs were compared against it. The new suite also exercises script equivalence and connected workflows. This is evidence for the tested cases, not a guarantee for every collection or future NLP dependency version.

## Intentional changes

- CLI `dedup` reports without tagging unless `--tag-duplicates` is supplied.
- CLI `invert` and `prune` preview by default and need `--apply` to mutate Anki.
- Python configuration defaults remain as before. Use `dry_run=True` explicitly in library code when you want previews.
- Connected dedup and pruning reject missing configured fields before mutations. Pure `Deduplicator.analyze` keeps its legacy missing-field classification.
- The offline dedup demo works in an installed wheel and writes a report; it no longer depends on the checkout's examples directory.
- Japanese/Vietnamese dependencies move to optional extras. Their tokenizer classes and language names remain available.
- Missing spaCy models and OpenCC produce warnings instead of silently changing behavior.
- Pruning snapshots selected note content before deletion. JSON snapshots do not contain media or scheduling.
- AnkiConnect retries read failures only; it does not replay uncertain writes.
- Query values and report filenames are escaped independently. Literal wildcard characters in deck names no longer expand the selection.
- Token caches validate their schema and write atomically. Dry runs never update them; tagging failures do not advance them.

## Cache semantics

The old token cache is an accumulated vocabulary seed, not a memoization cache or record of processed IDs. Its JSON format remains an array of strings. Reanalyzing an unchanged deck with its own previously saved vocabulary can classify all notes as redundant. Use it only for intentionally incremental input, separately for each language/model configuration. Report profiles and reference snapshots provide a more explicit way to compare collections without changing this legacy behavior.
