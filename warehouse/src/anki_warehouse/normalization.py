"""Shared deterministic silver transformations; no Anki or database writes."""

import unicodedata

from anki_insights.text import normalize_whitespace, visible_text

ISSUE_PREFIX = "anki_insights::quality::"
DEDUP_TAG = "token_duplicate"

# Default_Ignorable_Code_Point members outside the control/format categories
# and variation-selector ranges handled below (Unicode DerivedCoreProperties).
_INVISIBLE_MARKS = frozenset(
    "\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u3164\uffa0"
)


def clean_text(value: str | None, is_html: bool) -> str | None:
    if value is None:
        return None
    text = visible_text(value) if is_html else value
    return normalize_whitespace(unicodedata.normalize("NFC", text)) or None


def normalize_hanzi(value: str | None, is_html: bool = True) -> str | None:
    """NFKC, visible text, no whitespace/punctuation/format or variation marks.

    Simplified/traditional characters stay distinct. Latin letters, numbers, and
    symbols stay significant. Collisions become duplicate-hanzi issues, never a
    silent deduplication.
    """
    text = unicodedata.normalize("NFKC", clean_text(value, is_html) or "")
    return (
        "".join(
            char
            for char in text
            if not char.isspace()
            and char not in _INVISIBLE_MARKS
            and not unicodedata.category(char).startswith(("P", "C"))
            and not (
                "\ufe00" <= char <= "\ufe0f" or "\U000e0100" <= char <= "\U000e01ef"
            )
        )
        or None
    )


def business_tags(value: str | None) -> str:
    """Comparable user tags; dedup state is mirrored from Mandarin separately."""
    return " ".join(
        sorted(
            {
                unicodedata.normalize("NFC", tag)
                for tag in (value or "").split()
                if not tag.startswith(ISSUE_PREFIX) and tag != DEDUP_TAG
            }
        )
    )


def has_token_duplicate(value: str | None) -> bool:
    return DEDUP_TAG in (value or "").split()
