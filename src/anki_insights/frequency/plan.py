"""Translate profile matches into a verified selection, tag changes and a report."""

import json
from collections import defaultdict

from ..priority import DEFAULT_PRIORITY_TAGS, Priority
from ..reports import write_report
from .quality import Quality
from .selection import Candidate, select

OVERFLOW = "freq_word_overflow"
REVIEW = "freq_word_review"
PROTECTED = "freq_word_protected"


class FrequencyPlan:
    def __init__(
        self,
        language,
        rules,
        source_words,
        preferences,
        priority_tags=DEFAULT_PRIORITY_TAGS,
    ):
        if not source_words:
            raise ValueError("Minimization requires a nonempty frequent-word list")
        self.priority_tags = priority_tags
        self.foundation = set()
        self.advanced = set()
        self.minimum = preferences.minimum_coverage
        self.targets = {word: word for word in source_words}
        vocabulary = set(self.targets)
        self.quality = Quality(language, vocabulary, preferences)
        self.match = rules.frequency_matcher(vocabulary, self.quality.exclusions)
        self.notes = []
        self.issues = {}
        self.tagged = {OVERFLOW: set(), REVIEW: set()}
        self.changes = defaultdict(list)

    def collect(self, notes, fronts, written, reviewed):
        for note, front, words, forms in zip(
            notes, fronts, written, self.match(fronts), strict=True
        ):
            nid = note["noteId"]
            tags = {tag.casefold() for tag in note["tags"]}
            for tag, ids in self.tagged.items():
                if tag in tags:
                    ids.add(nid)
            # Share the list's strings across notes, even for large collections.
            hits = tuple(sorted(self.targets[w] for w in forms if w in self.targets))
            priority = self.priority_tags.classify(tags)
            if priority == Priority.FOUNDATION:
                self.foundation.add(nid)
            elif priority == Priority.ADVANCED:
                self.advanced.add(nid)
            protected = priority != Priority.REGULAR or PROTECTED in tags
            if not hits and not protected:
                # This note cannot be selected, so skip spelling and ranking.
                self.notes.append(Candidate(nid, hits))
                continue
            cost, issues = self.quality.evaluate(
                front,
                words,
                forms,
                hits,
                not reviewed.isdisjoint(note.get("cards", ())),
            )
            if issues:
                self.issues[nid] = issues
            self.notes.append(Candidate(nid, hits, cost, protected))

    def finish(self):
        self.selection = result = select(self.notes, self.minimum)
        self.review = result.kept.intersection(self.issues)
        for note in self.notes:
            nid = note.note_id
            for tag, desired in (
                (OVERFLOW, nid not in result.kept),
                (REVIEW, nid in self.review),
            ):
                if desired != (nid in self.tagged[tag]):
                    self.changes[("addTags" if desired else "removeTags", tag)].append(
                        nid
                    )
        self.summary = {
            "notes": len(self.notes),
            "targets": len(self.targets),
            "covered": len(result.retained),
            "minimum_coverage": self.minimum,
            "shortfalls": {
                w: result.available[w]
                for w in sorted(result.available)
                if result.available[w] < self.minimum
            },
            "mandatory": len(result.mandatory),
            "foundation": len(self.foundation),
            "advanced": len(self.advanced),
            "protected": sum(n.protected for n in self.notes),
            "selected": len(result.kept),
            "overflow": len(self.notes) - len(result.kept),
            "review": len(self.review),
            "tag_changes": sum(map(len, self.changes.values())),
            "exact": result.exact,
        }
        return result.retained.keys()

    def tag_changes(self):
        """Restore newly needed notes before marking other notes as overflow."""
        for action in ("removeTags", "addTags"):
            for tag in self.tagged:
                if ids := self.changes.get((action, tag)):
                    yield action, tag, ids

    def review_examples(self, limit=5):
        for nid in sorted(self.review)[:limit]:
            yield f"note {nid}: {', '.join(self.issues[nid])}"
        if len(self.review) > limit:
            yield f"{len(self.review) - limit} additional notes flagged for review"

    def rows(self):
        yield {"summary": self.summary}
        result = self.selection
        for note in self.notes:
            nid = note.note_id
            kept = nid in result.kept
            if nid in self.foundation:
                reason = "foundation"
            elif nid in self.advanced:
                reason = "advanced"
            elif note.protected:
                reason = "protected"
            elif nid in result.mandatory:
                reason = "mandatory"
            elif kept:
                reason = "coverage"
            else:
                reason = "redundant" if note.words else "no targets"
            yield {
                "note_id": nid,
                "selected": kept,
                "reason": reason,
                "matches": note.words,
                "depends_on_note": [
                    w for w in note.words if kept and result.retained[w] <= self.minimum
                ],
                "review": self.issues.get(nid, ()) if kept else (),
            }

    def write(self, path):
        write_report(
            path, (json.dumps(row, ensure_ascii=False) + "\n" for row in self.rows())
        )
