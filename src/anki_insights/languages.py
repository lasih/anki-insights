"""Supported language names and aliases."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    name: str
    aliases: tuple[str, ...] = ()


LANGUAGES = {
    "en": Language("english"),
    "id": Language("indonesian"),
    "zh": Language("mandarin", ("cn", "chinese")),
}
_ALIASES = {
    alias: code
    for code, language in LANGUAGES.items()
    for alias in (code, language.name, *language.aliases)
}


def language_code(language: str) -> str:
    try:
        return _ALIASES[language.lower().strip()]
    except KeyError:
        raise ValueError(f"Unsupported language: {language}") from None
