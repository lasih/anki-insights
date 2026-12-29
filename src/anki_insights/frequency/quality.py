"""Regional spelling checks and ranking. Suggestions never create coverage."""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache

from ..languages.english import SINGLE_L_VERBS, english_spelling_words

VARIANTS = {
    "en-AU": {
        **{verb + "l": verb for verb in SINGLE_L_VERBS},
        "analyze": "analyse",
        "apologize": "apologise",
        "behavior": "behaviour",
        "canceled": "cancelled",
        "canceling": "cancelling",
        "center": "centre",
        "centimeter": "centimetre",
        "color": "colour",
        "colorful": "colourful",
        "colorless": "colourless",
        "criticize": "criticise",
        "defense": "defence",
        "emphasize": "emphasise",
        "favor": "favour",
        "favorite": "favourite",
        "flavor": "flavour",
        "gasoline": "petrol",
        "gray": "grey",
        "harbor": "harbour",
        "honor": "honour",
        "humor": "humour",
        "jewelry": "jewellery",
        "kilometer": "kilometre",
        "labor": "labour",
        "liter": "litre",
        "millimeter": "millimetre",
        "mom": "mum",
        "neighbor": "neighbour",
        "neighborhood": "neighbourhood",
        "offense": "offence",
        "organization": "organisation",
        "organize": "organise",
        "realize": "realise",
        "recognize": "recognise",
        "rumor": "rumour",
        "theater": "theatre",
        "traveled": "travelled",
        "traveler": "traveller",
        "traveling": "travelling",
    },
    "es-MX": {
        "ordenador": "computadora",
        "móvil": "celular",
        "zumo": "jugo",
        "vosotros": "ustedes",
        "vosotras": "ustedes",
        "piscina": "alberca",
        "camarero": "mesero",
        "patata": "papa",
        "gafas": "lentes",
        "aparcamiento": "estacionamiento",
        "vídeo": "video",
        "chófer": "chofer",
    },
}


@dataclass(frozen=True)
class Preferences:
    minimum_coverage: int = 1
    prefer_short_sentences: bool = True
    prefer_reviewed_cards: bool = True
    language_variants: dict[str, str] = field(
        default_factory=lambda: {"en": "en-AU", "es": "es-MX"}
    )


def _edits(word):
    for i in range(len(word)):
        yield word[:i] + word[i + 1 :]


def spelling_checker(language, targets):
    """Bounded, conservative suggestions for unknown English words and repeats."""
    deletions = defaultdict(list)
    if language == "en":
        from lemminflect import getAllLemmas

        for word in sorted(targets):
            if word.isalpha() and 4 <= len(word) <= 32:
                for key in _edits(word):
                    deletions[key].append(word)

    @lru_cache(maxsize=16384)
    def suggest(word):
        if word in targets or not word.isalpha() or not 4 <= len(word) <= 32:
            return None
        repeated = re.sub(r"(.)\1{2,}", r"\1", word)
        if repeated in targets:
            return repeated
        if language != "en" or len(word) < 5 or getAllLemmas(word):
            return None
        if word in english_spelling_words():
            return None
        if word in deletions:
            return deletions[word][0]
        for i, key in enumerate(_edits(word)):
            if key in targets:
                return key
            if i + 1 < len(word):
                swapped = word[:i] + word[i + 1] + word[i] + word[i + 2 :]
                if swapped in targets:
                    return swapped
        return None

    return suggest


def _excluded_spellings(locale):
    """Index Australian exclusions by surface form, regardless of POS guesses."""
    if locale != "en-AU":
        return {}
    from lemminflect import getAllInflections

    index = {}
    for word, preferred in VARIANTS[locale].items():
        reason = f"{word} → {preferred}"
        index[word] = reason
        if preferred in SINGLE_L_VERBS:
            # Both spellings share forms like "fulfilled" and "fulfilling".
            index[word + "s"] = f"{word}s → {preferred}s"
            continue
        for inflections in getAllInflections(word).values():
            for spelling in inflections:
                index[spelling] = reason
    return index


class Quality:
    def __init__(self, language, targets, preferences):
        self.preferences = preferences
        self.targets = targets
        locale = preferences.language_variants.get(language)
        self.exclusions = _excluded_spellings(locale)
        self.variants = {} if self.exclusions else VARIANTS.get(locale, {})
        self.suggest = spelling_checker(language, targets)

    def spelling_warnings(self, written):
        if not self.exclusions:
            return ()
        # Inspect compounds and possessives without matching substrings.
        rejected = {
            self.exclusions[part]
            for word in written
            for part in re.split("[-'’]", word)
            if part in self.exclusions
        }
        return tuple(sorted(rejected))

    def evaluate(self, front, written, forms, hits, reviewed):
        # Spanish comparisons include synthetic equivalents (video ↔ vídeo).
        # Only the actual spelling on the front should affect regional quality.
        variants = {
            w
            for w in (written | forms) & self.variants.keys()
            if w in written or self.variants[w] not in forms
        }
        issues = self.spelling_warnings(written) + tuple(
            f"{w} → {self.variants[w]}" for w in sorted(variants)
        )
        typos = []
        for word in sorted(written - self.targets - variants):
            if word in self.exclusions:
                continue
            suggestion = self.suggest(word)
            # A regular plural like "gamers" may be absent from the dictionary
            # even though the sentence matcher correctly identified "gamer".
            if not suggestion or (suggestion in hits and word == suggestion + "s"):
                continue
            typos.append(f"possible typo: {word} → {suggestion}")
        cost = (
            len(issues),
            len(typos),
            max(0, len(written) - len(hits)),
            len(front) if self.preferences.prefer_short_sentences else 0,
            int(self.preferences.prefer_reviewed_cards and not reviewed),
        )
        return cost, issues + tuple(typos)
