# anki-insights

Curate Anki sentence decks and compare their vocabulary with frequency lists.
English and Indonesian use spaCy; Mandarin uses Jieba. French, Spanish, Japanese,
and Vietnamese are also supported.

## Install

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[nlp]'
python -m spacy download en_core_web_sm
```

Anki commands require Anki running with AnkiConnect at `http://localhost:8765`.
Offline comparison uses saved inventories. NLP dependencies load only when needed.

## Find missing vocabulary

Place your frequency source under `data/<language>/sources/`, then run:

```bash
anki-insights deck-vocabulary --deck "🇮🇩" --language id --normalization lemma
anki-insights frequency-vocabulary data/indonesian/sources/frequent_words.txt --language id --normalization lemma
anki-insights missing-words --language id --normalization lemma
```

The Indonesian results are in `data/indonesian/vocabulary/`:

- `id_missing_lemmas.txt`: compact targets for planning new sentences.
- `id_missing_words.txt`: original frequent forms still missing or requiring review.
- `id_coverage.csv`: exact, lemma, related-root, and missing matches with evidence.

Use `en` for English and `zh` for Mandarin. Keep `--normalization lemma` on all
three commands. Refresh the deck inventory and comparison after changing a deck.

## Review compaction candidates

```bash
anki-insights dedup --deck "🇮🇩" --language id --normalization lemma --no-tag-duplicates
```

Indonesian reports go to `data/indonesian/reports/`. Omit `--no-tag-duplicates` to refresh the
`lemma_review` and `lemma_duplicate` tags in Anki. The command does not remove
notes. Review meaning and grammar before deleting candidates: vocabulary
coverage is not sentence equivalence or a measure of mastery.

## Project layout

```text
src/anki_insights/  Application package and public Python API
tests/             Unit and integration tests
docs/              Command reference and architecture
data/              Local files grouped by language (ignored)
.github/           CI, releases, and repository automation
pyproject.toml     Dependencies, packaging, and development settings
```

[Full command and API reference](docs/usage.md) ·
[Architecture and development](docs/architecture.md) ·
[Local data layout and migration](data/README.md)

## Development

```bash
python -m pip install -e '.[nlp,testing]'
ruff check .
ruff format --check .
mypy src/anki_insights
pytest --cov=anki_insights
python -m build
```

Tests use fake Anki clients. Language integration tests use the installed NLP
libraries and models. Public imports remain available from `anki_insights` and
the existing modules; output defaults now live under `data/`.
