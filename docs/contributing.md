# Contributing

Install the testing and docs extras. Run the test suite, Ruff checks and formatting, strict mypy checks, the strict documentation build, and a package build.

Deduplication's frozen pre-revamp fixtures are compatibility evidence. Do not update them merely to make a new implementation pass. Add tests for new failure behavior and preserve the original coverage rule.

Use temporary paths and fake Anki clients. Automated development and CI must not mutate real collections. Report templates live in `src/anki_insights/templates` and must remain included in the built package.
