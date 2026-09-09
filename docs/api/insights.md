# Insights and planning

```python
from anki_insights import analyze_deck, build_tokenizer, load_notes, plan_study, write_report

tokenizer = build_tokenizer("zh")
notes = load_notes("candidates.json")
reference = load_notes("reference.json")
report = analyze_deck(notes, tokenizer, language="zh", reference_notes=reference)
paths = write_report(report, "reports/candidates")
plan = plan_study(notes, reference, tokenizer, max_new_tokens=2, limit=10)
```

Token frequency counts the number of notes containing each token. Coverage measures vocabulary overlap with reference notes; it is not a retention score. Exact groups compare visible text, ignoring case and whitespace. The nested `deduplication` result uses unchanged legacy normalization and rules.

`to_dict()` produces a JSON-compatible object with `schema_version: 1`. `write_report` returns paths to HTML, JSON, and CSV artifacts and overwrites those three files in the chosen output directory on repeated runs.

::: anki_insights.insights

::: anki_insights.planner

::: anki_insights.collection

::: anki_insights.config
