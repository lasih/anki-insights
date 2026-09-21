"""Shared Anki markup extraction and ordered tokenization."""

from collections.abc import Iterable, Iterator

from .iterables import batches
from .notes import AnkiNote, required_field_value
from .text import cloze_text, normalize_whitespace, visible_text
from .tokenizers import Tokenizer, has_word_character, tokenize_many


def surface_tokens(
    texts: Iterable[str], tokenizer: Tokenizer, *, batch_size: int = 256
) -> Iterator[tuple[str, set[str]]]:
    cleaned = (normalize_whitespace(cloze_text(visible_text(text))) for text in texts)
    for batch in batches(cleaned, batch_size):
        for text, tokens in zip(batch, tokenize_many(tokenizer, batch), strict=True):
            yield (
                text,
                {token for token in tokens if has_word_character(token)}
                if text
                else set(),
            )


def tokenized_notes(
    notes: Iterable[AnkiNote], tokenizer: Tokenizer, field: str = "Front"
) -> Iterator[tuple[int, str, set[str]]]:
    if not field.strip():
        raise ValueError("field must not be empty")
    for batch in batches(notes, 256):
        texts = (required_field_value(note, field) for note in batch)
        for note, (text, words) in zip(
            batch, surface_tokens(texts, tokenizer), strict=True
        ):
            yield note["noteId"], text, words
