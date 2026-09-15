"""Ordered note tokenization and lexical analysis."""

from collections.abc import Iterable, Iterator

from .iterables import batches
from .normalization import Lexeme, LexicalNormalizer, learning_text
from .notes import AnkiNote, field_value, required_field_value
from .text import normalize_whitespace, strip_html
from .tokenizers import BatchTokenizer, Tokenizer


def analyzed_notes(
    notes: Iterable[AnkiNote], normalizer: LexicalNormalizer, field: str = "Front"
) -> Iterator[tuple[int, str, list[Lexeme]]]:
    for batch in batches(notes, 256):
        texts = [required_field_value(note, field) for note in batch]
        for note, text, words in zip(
            batch, texts, normalizer.analyze_many(texts), strict=True
        ):
            yield note["noteId"], learning_text(text), words


def tokenized_notes(
    notes: Iterable[AnkiNote], tokenizer: Tokenizer, field: str = "Front"
) -> Iterator[tuple[int, str, set[str]]]:
    def text(note: AnkiNote) -> str:
        return normalize_whitespace(strip_html(field_value(note, field)))

    if isinstance(tokenizer, BatchTokenizer):
        for batch in batches(notes, 256):
            texts = [text(note) for note in batch]
            for note, value, words in zip(
                batch, texts, tokenizer.tokenize_many(texts), strict=True
            ):
                yield note["noteId"], value, words if value else set()
    else:
        for note in notes:
            value = text(note)
            yield note["noteId"], value, tokenizer.tokenize(value) if value else set()
