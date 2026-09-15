"""Explicit, inspectable lexical normalization shared by coverage and dedup."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from importlib.metadata import version

from .languages import LANGUAGES, language_code
from .text import cloze_text, normalize_whitespace, visible_text
from .tokenizers import build_tokenizer, has_word_character

_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'"})
NORMALIZATION_STRATEGY = "conservative-lemma-v4"


def word_form(text: str) -> str:
    text = text.translate(_APOSTROPHES)
    return unicodedata.normalize("NFC", text.casefold()).strip()


def learning_text(text: str) -> str:
    """Keep case for contextual models; normalize word keys after analysis."""
    cleaned = cloze_text(visible_text(text)).translate(_APOSTROPHES)
    return normalize_whitespace(unicodedata.normalize("NFC", cleaned))


@dataclass(frozen=True, order=True)
class Lexeme:
    form: str
    lemma: str
    root: str
    grammar: str = ""

    def to_dict(self) -> dict[str, str]:
        return vars(self).copy()


class IndonesianNormalizer:
    """Conservative voice/clitic rules; broad lookup roots are review hints.

    Derivational suffixes and ber-/ter-/peN- forms remain distinct lemmas.
    Unknown forms remain unchanged. These rules are intentionally incomplete.
    """

    # Some affixed words have independent meanings. Preserve these without a
    # contextual Indonesian model; their dictionary roots remain review hints.
    _lexical_forms = {
        "akhirnya",
        "awalnya",
        "khususnya",
        "sebelumnya",
        "sesudahnya",
        "berikutnya",
        "seharusnya",
        "sebaiknya",
        "biasanya",
        "rupanya",
        "sebenarnya",
        "tentunya",
        "sayangnya",
        "setidaknya",
        "agaknya",
        "untungnya",
        "soalnya",
        "adalah",
        "mengapa",
        "menurut",
        "menarik",
        "melainkan",
        "mengenai",
        "melalui",
        "menyeluruh",
    }
    _clitics = ("nyalah", "kulah", "mulah", "nya", "ku", "mu", "lah", "kah", "tah")
    # A dictionary-valid remainder alone cannot distinguish Paskah from pas-kah
    # or naskah from nas-kah. Unlisted question forms need whole-word evidence.
    _question_hosts = {
        "ada",
        "apa",
        "benar",
        "bisa",
        "boleh",
        "bukan",
        "dapat",
        "mana",
        "mau",
        "siapa",
        "sudah",
        "tahu",
        "tidak",
        "pernah",
        "belum",
    }

    def __init__(self, lookup: Mapping[str, str]) -> None:
        # spaCy Table hashes its keys internally; preserve its string lookups.
        self.lookup = lookup
        self.roots = set(lookup.values())

    @staticmethod
    def _active_forms(base: str) -> set[str]:
        forms = {
            prefix + base for prefix in ("me", "mem", "men", "meng", "meny", "menge")
        }
        if base and base[0] in "ptks":
            forms.add(
                {"p": "mem", "t": "men", "k": "meng", "s": "meny"}[base[0]] + base[1:]
            )
        return forms

    def _passive_base(self, word: str) -> tuple[str, str] | None:
        candidate = word[2:] if word.startswith("di") else ""
        if not candidate or word in self.roots:
            return None
        # Require a dictionary-supported voice pair, not just a valid remainder
        # (e.g. "disini" is not a passive verb with the base "sini"). The active
        # lookup also recognizes productive suffixes absent as standalone entries.
        for related in (word, *sorted(self._active_forms(candidate))):
            root = self.lookup.get(related)
            if root and candidate in {root, root + "kan", root + "i"}:
                return candidate, root
        return None

    def _host_root(self, word: str) -> str | None:
        """Require lexical evidence before treating a remainder as a clitic host."""
        if root := self.lookup.get(word):
            return root
        if (
            word in self.roots
            or word in self._lexical_forms
            or word in self._question_hosts
        ):
            return word
        if passive := self._passive_base(word):
            return passive[1]
        return None

    def _clitic_base(self, form: str, suffix: str) -> str | None:
        if not form.endswith(suffix):
            return None
        candidate = form[: -len(suffix)].removesuffix("-")
        candidate_root = self._host_root(candidate) if candidate else None
        if candidate_root is None:
            return None
        full_root = self.lookup.get(form)
        # A valid remainder alone is not evidence for a suffix boundary:
        # memangku belongs to pangku, not memang + ku. Contradictory or
        # ambiguous dictionary evidence must not establish vocabulary coverage.
        if full_root is not None and full_root != candidate_root:
            return None
        if suffix in {"nyalah", "kulah", "mulah"}:
            intermediate = form[:-3].removesuffix("-")
            intermediate_root = self.lookup.get(intermediate)
            # Check the inner boundary too: removing -lah must not hide a
            # lexical ending (memangkulah) or an exception (akhirnyalah).
            if (
                intermediate in self.roots
                or intermediate in self._lexical_forms
                or (
                    intermediate_root is not None
                    and intermediate_root != candidate_root
                )
            ):
                return None
        if (
            suffix in {"kah", "tah"}
            and candidate not in self._question_hosts
            and not form.endswith("-" + suffix)
            and full_root != candidate_root
        ):
            return None
        return candidate

    def analyze(self, surface: str) -> Lexeme:
        form = word_form(surface)
        base = form
        features: list[str] = []
        if form not in self.roots and form not in self._lexical_forms:
            for suffix in self._clitics:
                if candidate := self._clitic_base(form, suffix):
                    base = candidate
                    features.append(f"Clitic={suffix}")
                    break
        root = word_form(self.lookup.get(base, base))
        lemma = base
        if base in self._lexical_forms:
            return Lexeme(form, lemma, root, "|".join(features))
        passive = self._passive_base(base)
        if passive:
            return Lexeme(
                form,
                passive[0],
                word_form(passive[1]),
                "|".join([*features, "Voice=Pass"]),
            )
        # A lookup-confirmed root anchors the rule. Do not blindly strip prefixes
        # from lexical words such as "menang", "tamu", "buku", or "kamu".
        if root != base and " " not in root:
            for suffix in ("", "kan", "i"):
                candidate = root + suffix
                if base == "di" + candidate:
                    lemma = candidate
                    features.append("Voice=Pass")
                    break
                if base in self._active_forms(candidate):
                    lemma = candidate
                    features.append("Voice=Act")
                    break
        return Lexeme(form, lemma, root, "|".join(features))


class LexicalNormalizer:
    """No silent surface fallback when a lemmatizer/model is required."""

    def __init__(self, language: str) -> None:
        self.language = language_code(language)
        spec = LANGUAGES[self.language]
        self.profile = {"strategy": NORMALIZATION_STRATEGY, "language": self.language}
        self._nlp = None
        self._indonesian = None
        self._tokenizer = None
        if spec.package == "spacy":
            import spacy

            self.profile["spacy"] = spacy.__version__
            if self.language == "id":
                from spacy.lookups import load_lookups

                try:
                    lookup = load_lookups("id", ["lemma_lookup"]).get_table(
                        "lemma_lookup"
                    )
                except ValueError as exc:
                    raise ValueError(
                        "Indonesian lemma mode requires spacy-lookups-data. "
                        "Install with: pip install 'anki-insights[nlp]'"
                    ) from exc
                self._indonesian = IndonesianNormalizer(lookup)
                self._nlp = spacy.blank("id")
                self.profile["lookups"] = version("spacy-lookups-data")
                self.profile["lookup_sha256"] = hashlib.sha256(
                    json.dumps(
                        dict(lookup), sort_keys=True, ensure_ascii=False
                    ).encode()
                ).hexdigest()
            else:
                model = spec.model
                assert model is not None
                try:
                    self._nlp = spacy.load(model, disable=["parser", "ner"])
                except OSError as exc:
                    raise ValueError(
                        f"Lemma mode requires {model}. Install with: python -m spacy download {model}"
                    ) from exc
                if "lemmatizer" not in self._nlp.pipe_names:
                    raise ValueError(f"{model} has no lemmatizer")
                self.profile["model"] = model
                self.profile["model_version"] = self._nlp.meta["version"]
        else:
            self._tokenizer = build_tokenizer(self.language)
            package = spec.package
            self.profile[package] = version(package)
            if self.language == "ja":
                self.profile["sudachidict-core"] = version("sudachidict-core")
            if self.language == "zh":
                self.profile["opencc"] = (
                    version("opencc-python-reimplemented")
                    if getattr(self._tokenizer, "_converter", None) is not None
                    else "disabled"
                )

    def analyze_many(self, texts: Iterable[str]) -> Iterator[list[Lexeme]]:
        cleaned = (learning_text(text) for text in texts)
        if self._nlp is None:
            assert self._tokenizer is not None
            for text in cleaned:
                yield sorted(
                    {
                        Lexeme(form, form, form)
                        for t in self._tokenizer.tokenize(text)
                        if has_word_character(t) and (form := word_form(t))
                    }
                )
            return
        for doc in self._nlp.pipe(cleaned, batch_size=256):
            words: set[Lexeme] = set()
            for token in doc:
                if (
                    token.is_space
                    or token.is_punct
                    or token.like_url
                    or token.like_email
                ):
                    continue
                form = word_form(token.text)
                if not has_word_character(form):
                    continue
                if self._indonesian is not None:
                    words.add(self._indonesian.analyze(form))
                else:
                    lemma = word_form(token.lemma_ or token.text)
                    grammar = ":".join(
                        part for part in (token.pos_, str(token.morph)) if part
                    )
                    if self.language == "en" and form in {"'s", "'d"}:
                        # spaCy's fixed expansion can turn "I'd gone" into
                        # "would", or "He's eaten" into "be". Keep ambiguous
                        # contractions for review instead of asserting coverage.
                        lemma = form
                        grammar = "|".join(filter(None, (grammar, "Ambiguous=Yes")))
                    words.add(Lexeme(form, lemma, lemma, grammar))
            yield sorted(words)

    def analyze(self, text: str) -> list[Lexeme]:
        return next(self.analyze_many([text]))
