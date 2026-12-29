# Maintain the code

For new decks or workflow combinations, [edit JSON](workflows.md). Change Python when you need new language rules or processing steps.

## Add a language profile

1. Create `src/anki_insights/languages/example.py`. Inherit the [written-word defaults](../src/anki_insights/languages/base.py) and override only what changes.
2. Import the class in [languages/__init__.py](../src/anki_insights/languages/__init__.py) and add `"example": Example(),` to `PROFILES`.
3. Set a deck entry to `{"name":"Practice","profile":"example"}` and preview it.

```python
from .base import Language, written_words


class Example(Language):
    name = "Example"

    def split(self, text):
        return written_words(text.replace("’", "'"))
```

| Hook | Return or set |
| --- | --- |
| `split(text)` | Written words in reading order. |
| `words_many(texts, vocabulary=None)` | Yield one set per front for batch segmentation. |
| `review_fronts(fronts)` | Review messages for cleaned fronts. |
| `read_source(text)` | Unique targets as an ordered list or a set for sorted output. |
| `comparison_matcher(targets)` | Return a function that takes a batch of cleaned fronts and yields a set of forms for each front, including empty sets. [Frequent-word selection](frequent-words.md) uses this matcher by default. |
| `frequency_matcher(targets, ignored_spellings)` | Override when a profile needs to skip individual spellings before finding lemmas. Preserve the rest of each front for context. |
| `generated_field` | A `GeneratedField` with a field name and converter factory. Empty results or `ValueError` clear the field and flag the note. |
| `default_model` | Fallback note type for flipped cards. |

Load optional libraries inside the methods that use them. Add a profile extra to [pyproject.toml](../pyproject.toml), declare import names in `word_modules`, `comparison_modules` or `field_modules` and update the extras in `.github/workflows/ci.yml`.

To retire a profile, remove workflow references, its registry entry and import, then its module and exclusive dependencies.

## Find the right file

| Change | Location |
| --- | --- |
| Commands and setup | [cli.py](../src/anki_insights/cli.py), [setup.py](../src/anki_insights/setup.py) |
| Options and step selection | [config.py](../src/anki_insights/config.py), [runner.py](../src/anki_insights/runner.py) |
| Reverse notes and AnkiConnect | [flip.py](../src/anki_insights/flip.py), [anki.py](../src/anki_insights/anki.py) |
| Per-deck analysis and report writes | [workflows.py](../src/anki_insights/workflows.py) and [reports.py](../src/anki_insights/reports.py) |
| Foundation and protected tags | [priority.py](../src/anki_insights/priority.py) |
| Frequent-word selection | [selection.py](../src/anki_insights/frequency/selection.py) takes candidates with distinct targets, a cost tuple and a protected flag. It needs no language or Anki libraries. |
| Selection preferences and reports | [quality.py](../src/anki_insights/frequency/quality.py) supplies spelling rules and ranks matching notes. [plan.py](../src/anki_insights/frequency/plan.py) computes tag changes and report rows. |
| Packaged lists and examples | [MANIFEST.in](../MANIFEST.in), [data sources](languages.md) |

Keep preview and apply on the same analysis path. To preview from Python, use the same runner as the CLI.

```python
from anki_insights.config import load_workflow
from anki_insights.runner import run_workflow

status = run_workflow(load_workflow("study.json"), dry_run=True)
```

The runner returns zero on success or one for deck failures. Invalid inputs raise before sync.

## Verify changes

```bash
python -m pip install -e '.[en,es,ru,zh]' pytest
python -m pytest -q
```

Tests block live AnkiConnect calls. Cover written forms, comparison forms, report ordering, preview and a second run with no new changes. CI also tests the packaged example with the base installation.

Run `python -m pytest -q tests/test_foundation.py` for the published Australian deck alone. The test reads the TSV with its import headers and runs the offline audit with all protection removed. It checks unique pairs, punctuation, sentence counts, practice with *hadn't*, complete coverage and the contribution of every note. Review naturalness and translation accuracy separately when revising the deck. Update the expected counts only after reviewing a deliberate revision.
