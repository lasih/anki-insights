# Getting started

Install from the repository with `python -m pip install .` (Python 3.11+). For English lemmatization, run `python -m spacy download en_core_web_sm`. Run `anki-insights doctor --language en --offline` to see the tokenizer actually being used.

## First report

```bash
anki-insights analyze --input examples/fixtures/english.json --output-dir reports/english
anki-insights analyze --input examples/fixtures/mandarin.json --language zh --output-dir reports/mandarin
```

Each directory contains `index.html` (open in your browser), `insights.json` (versioned structured output), and `dedup.csv` (the original dedup report columns). Search and status filters work offline; use Print / save PDF to share a static report. Note content is HTML-escaped, and the dashboard loads no remote code or fonts. Reports contain your note text, so share them intentionally.

## Input formats

JSON uses the AnkiConnect note shape; extra metadata is retained by snapshots:

```json
[
  {"noteId": 1, "fields": {"Front": {"value": "学习"}, "Back": {"value": "to study"}}}
]
```

JSON snapshots from `anki-insights snapshot` are also accepted. IDs must be unique integers, and fields must contain string `value` properties.

CSV and TSV require a header containing field names, such as `Front,Back,Audio`. Each row becomes a note with a synthetic one-based ID. These IDs identify imported rows, not notes in your live collection. Plain `.txt` files use one prompt per line and the field selected by `--field`. They have no translations unless those are supplied in a richer format. This is not an APKG or arbitrary Anki-export parser; remove Anki export metadata lines and provide the documented header when using TSV.

The front field must exist on every analyzed note. Missing/blank translations produce quality flags. Use `anki-insights models` to find the actual field names for your note types.

## Connect to Anki

Install [AnkiConnect](https://git.sr.ht/~foosoft/anki-connect), open Anki, and run:

```bash
anki-insights doctor
anki-insights decks
anki-insights models
anki-insights analyze --deck "English" --language en --output-dir reports/english
```

Use `--anki-url` for a nondefault endpoint, and `ANKI_CONNECT_API_KEY` for authentication. Analysis, snapshots, diagnostics, and planning do not change your collection. Connected reads are batched and retain the requested note order. Anki search order determines which note introduces a token first; reorder offline input when you want explicit control.

## Repeated runs

Create an `anki-insights.toml`:

```toml
[profiles.english]
deck = "English"
language = "en"
output_dir = "reports/english"

[profiles.mandarin]
deck = "Mandarin"
language = "zh"
field = "Hanzi"
back_field = "Meaning"
max_words = 15
output_dir = "reports/mandarin"
```

Run `anki-insights run`, or `anki-insights run --profile mandarin`. File paths resolve relative to the TOML file. Profiles can use `input = "notes.json"` instead of `deck`, and `reference = "known.json"` for vocabulary comparison. Profiles only generate reports and cannot enable collection writes.
