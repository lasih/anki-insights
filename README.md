# Anki Insights

Maintain Anki vocabulary decks, create missing reverse cards and check vocabulary coverage. [First setup](#first-setup) · [Edit workflows](docs/workflows.md) · [Maintain the code](docs/extending.md)

## Daily use

Open Anki with AnkiConnect enabled. From the project directory, run `.venv/bin/anki-insights`.

| Menu | Action |
| --- | --- |
| **1 · Run** | Flip configured pairs, then maintain each deck. |
| **2 · Preview** | Show proposed changes without changing Anki or reports. |
| **3 · Compare** | Run maintenance and write [missing-word reports](docs/workflows.md#word-lists). |
| **4 · Flip** | Review and confirm a one-way flip. |

**Preview first.** CLI maintenance and flips apply immediately when you remove `--dry-run`. Use your deck codes and activate the environment once per terminal.

```bash
source .venv/bin/activate
anki-insights --compare --dry-run           # Full run with word lists
anki-insights --deck ru --compare --dry-run # Russian only, no flips
anki-insights --flip en es --dry-run        # English → Spanish only
```

`!DUPLICATED` means every front word appeared earlier in that deck. Tags and `vocabulary/CODE_words.txt` use written forms. Only comparisons use lemmas and write `CODE_missing.txt`.

## First setup

Use Python 3.10+ and notes with `Front` and `Back`. Mandarin field generation also needs `Pinyin`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
anki-insights --init
```

Choose decks and profiles, then press Enter to save `workflow.json`. Automatic flipping starts off. Skip `--init` if already configured.

Install [optional language tools](docs/languages.md) before previewing. For all five bundled profiles, run `python -m pip install -e '.[en,es,ru,zh]'`.

## Routine maintenance

1. Edit [decks, pairs or steps](docs/workflows.md) in `workflow.json`. Keep a backup of this local file.
2. After dependency changes, repeat the install command with your chosen extras.
3. Check `anki-insights --help`, then `anki-insights --dry-run`. Add `--compare` to check lists too.

The [five-deck example](docs/workflows.md#five-deck-example) runs only when selected.
