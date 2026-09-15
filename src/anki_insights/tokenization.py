"""Ordered note tokenization and lexical analysis."""

from collections.abc import Iterable, Iterator

from .iterables import batches
from .normalization import Lexeme, LexicalNormalizer, learning_text, word_form
from .notes import AnkiNote, field_value, required_field_value
from .text import normalize_whitespace, visible_text
from .tokenizers import BatchTokenizer, Tokenizer, has_word_character, tokenize_many


def surface_tokens(
    texts: Iterable[str], tokenizer: Tokenizer, *, batch_size: int = 256
) -> Iterator[tuple[str, set[str]]]:
    """Normalize raw fields once, sharing surface words across all workflows."""
    cleaned = (word_form(learning_text(text)) for text in texts)
    for batch in batches(cleaned, batch_size):
        for text, tokens in zip(batch, tokenize_many(tokenizer, batch), strict=True):
            words = {
                word
                for token in tokens
                if (word := word_form(token)) and has_word_character(word)
            }
            yield text, words if text else set()


class SurfaceTokenizer:
    """Adapt a language segmenter to the shared surface normalization rules."""

    def __init__(self, tokenizer: Tokenizer) -> None:
        self._tokenizer = tokenizer

    def analyze_many(self, texts: Iterable[str]) -> Iterator[tuple[str, set[str]]]:
        return surface_tokens(texts, self._tokenizer)

    def tokenize(self, text: str) -> set[str]:
        return next(self.analyze_many([text]))[1]

    def tokenize_many(self, texts: Iterable[str]) -> Iterator[set[str]]:
        return (words for _, words in self.analyze_many(texts))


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
    if isinstance(tokenizer, SurfaceTokenizer):
        for batch in batches(notes, 256):
            texts = [required_field_value(note, field) for note in batch]
            for note, (value, words) in zip(
                batch, tokenizer.analyze_many(texts), strict=True
            ):
                yield note["noteId"], value, words
        return

    def text(note: AnkiNote) -> str:
        return normalize_whitespace(visible_text(field_value(note, field)))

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
