# Contributing

Install with `python -m pip install -e '.[testing,docs]'`. Run `pytest`, `ruff check src tests`, `ruff format --check src tests`, `mypy src/anki_insights`, and `mkdocs build --strict` before submitting a change.

Keep pure analysis separate from Anki writes. Use fixtures and fake clients in tests; automated tests must not touch a live collection. Write outputs under pytest's `tmp_path`.

Deduplication compatibility is a core requirement. The golden fixtures in `tests/fixtures/dedup_legacy.json` were captured before the version 2 revamp. Do not regenerate them to accommodate changed results without explicitly documenting and reviewing the behavioral change.

When adding language support, define token normalization and fallback behavior. Do not infer word counts from unique token sets. Ship any required report assets in wheels and test outside the repository directory.
