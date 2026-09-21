# anki-insights

Find missing vocabulary, compact sentence decks, and copy reversed notes in Anki.
Supports English, Indonesian, Mandarin, French, Spanish, Japanese, and Vietnamese.

For linked Mandarin, English, and Indonesian decks, the
[DuckDB + dbt warehouse](docs/warehouse.md) loads text exports, creates queryable
bronze/silver/gold models, and checks that every normalized hanzi phrase has exactly
one note in each language, matching existing emoji tags and translation fields.
Run `anki-insights warehouse-check` to refresh from Anki and flag each failing note
with an issue-specific tag.
The same check mirrors Mandarin's `token_duplicate` tag to its translations and
clears it there when the Mandarin note is no longer marked.

## Install

Requires Python 3.11+. Live-deck commands also need Anki with AnkiConnect running
at `http://localhost:8765`; the warehouse works offline from exported files.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[nlp]'
```

English lemma analysis also needs `python -m spacy download en_core_web_sm`.
Indonesian needs no model download. Saved inventories can be compared offline.

## Use

Language command guides: [Indonesian 🇮🇩](data/indonesian/README.md) ·
[Mandarin 🇨🇳](data/mandarin/README.md) · [English 🇦🇺](data/english/README.md).

Put a UTF-8 frequency list in `data/indonesian/sources/frequent_words.txt`, one word
per line, most frequent first. Replace `🇮🇩` with your deck name.

```bash
anki-insights frequency-vocabulary data/indonesian/sources/frequent_words.txt --language id --normalization lemma
anki-insights deck-vocabulary --deck "🇮🇩" --language id --normalization lemma
anki-insights missing-words --language id --normalization lemma
anki-insights frequency-dedup --deck "🇮🇩" --language id --dry-run
```

Missing targets: `data/indonesian/vocabulary/id_missing_lemmas.txt`.
Selection report: `data/indonesian/reports/frequency_selection.csv`.

Review the report, then omit `--dry-run` to refresh `frequency_duplicate` tags.
Selection verifies that the same frequency entries remain covered before tagging.
It never deletes notes. Review sentence meaning and grammar before archiving
candidates outside the selected deck and its subdecks.

After editing Anki, rerun `deck-vocabulary` and `missing-words`. Coverage measures
words represented in the deck, not mastery or sentence quality.

After upgrading from an earlier normalization profile, regenerate both frequency
and deck inventories with `--normalization lemma`. The corrected Indonesian rules
reject conflicting suffix splits; old lemma evidence must be regenerated.

Use `anki-insights COMMAND --help` for options.
[Commands and files](docs/usage.md) · [Development](docs/architecture.md)
