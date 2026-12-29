"""Optional, exact Anki note tags shared by both selection workflows."""

from dataclasses import dataclass
from enum import IntEnum


class Priority(IntEnum):
    FOUNDATION = 0
    PROTECTED = 1
    REGULAR = 2


@dataclass(frozen=True)
class PriorityTags:
    foundation: bool = True
    protected: bool = True

    def classify(self, tags):
        names = {tag.casefold() for tag in tags}
        if self.foundation and "foundation" in names:
            return Priority.FOUNDATION
        if self.protected and "protected" in names:
            return Priority.PROTECTED
        return Priority.REGULAR


DEFAULT_PRIORITY_TAGS = PriorityTags()
