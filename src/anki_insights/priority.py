"""Optional, exact Anki note tags shared by both selection workflows."""

from dataclasses import dataclass
from enum import IntEnum


class Priority(IntEnum):
    PROTECTED = 0
    FOUNDATION = 1
    ADVANCED = 2
    REGULAR = 3


@dataclass(frozen=True)
class PriorityTags:
    foundation: bool = True
    protected: bool = True
    advanced: bool = True

    def classify(self, tags):
        names = {tag.casefold() for tag in tags}
        if self.protected and "protected" in names:
            return Priority.PROTECTED
        if self.foundation and "foundation" in names:
            return Priority.FOUNDATION
        if self.advanced and "advanced" in names:
            return Priority.ADVANCED
        return Priority.REGULAR


DEFAULT_PRIORITY_TAGS = PriorityTags()
