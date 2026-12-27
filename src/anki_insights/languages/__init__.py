"""Register specialized rules here. Other deck codes use written words."""

from .base import Language
from .english import English
from .indonesian import Indonesian
from .mandarin import Mandarin
from .russian import Russian
from .spanish import Spanish

PROFILES = {
    "plain": Language(),
    "en": English(),
    "es": Spanish(),
    "id": Indonesian(),
    "zh": Mandarin(),
    "ru": Russian(),
}
PLAIN = PROFILES["plain"]


def profile(code: str) -> Language:
    return PROFILES.get(code, PLAIN)
