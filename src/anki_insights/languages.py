from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    name: str
    package: str = "spacy"
    model: str | None = None
    aliases: tuple[str, ...] = ()


LANGUAGES = {
    "en": Language("english", model="en_core_web_sm"),
    "fr": Language("french", model="fr_core_news_sm"),
    "es": Language("spanish", model="es_core_news_sm"),
    "id": Language("indonesian"),
    "zh": Language("mandarin", "jieba", aliases=("cn", "chinese")),
    "ja": Language("japanese", "sudachipy", aliases=("jp",)),
    "vi": Language("vietnamese", "underthesea"),
}
_ALIASES = {
    alias: code
    for code, language in LANGUAGES.items()
    for alias in (code, language.name, *language.aliases)
}


def language_code(language: str) -> str:
    """Return the canonical code for a supported language or alias."""
    try:
        return _ALIASES[language.lower().strip()]
    except KeyError:
        raise ValueError(f"Unsupported language: {language}") from None
