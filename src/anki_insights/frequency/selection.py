"""Deterministic set multicover. No Anki, NLP or file dependencies."""

import heapq
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Candidate:
    note_id: int
    words: tuple[str, ...]  # sorted, distinct target words on this front
    cost: tuple[int, ...] = ()
    protected: bool = False


@dataclass(frozen=True)
class Selection:
    kept: frozenset[int]
    mandatory: frozenset[int]
    available: Counter
    retained: Counter
    exact: bool


def _greedy(options, need):
    """Lazy heap: gains only decrease, so stale priorities are upper bounds."""
    heap = [(-len(words), note.cost, note.note_id) for words, note in options]
    heapq.heapify(heap)
    by_id = {note.note_id: words for words, note in options}
    remaining = need.copy()
    selected = []
    while remaining:
        previous, cost, nid = heapq.heappop(heap)
        gain = [w for w in by_id[nid] if w in remaining]
        if -previous == len(gain):
            selected.append(nid)
            for w in gain:
                remaining[w] -= 1
                if not remaining[w]:
                    del remaining[w]
        elif gain:
            heapq.heappush(heap, (-len(gain), cost, nid))

    # A later choice can make an earlier one redundant.
    counts = Counter(w for nid in selected for w in by_id[nid])
    keep = set(selected)
    for nid in reversed(selected):
        if all(counts[w] > need[w] for w in by_id[nid]):
            counts.subtract(by_id[nid])
            keep.remove(nid)
    return keep


def _components(options, need):
    """Connect words that a single candidate could cover together."""
    parent = {w: w for w in need}

    def root(word):
        while parent[word] != word:
            parent[word] = parent[parent[word]]
            word = parent[word]
        return word

    for words, _ in options:
        first = root(words[0])
        for word in words[1:]:
            parent[root(word)] = first

    requirements = defaultdict(dict)
    for word, count in need.items():
        requirements[root(word)][word] = count
    components = defaultdict(list)
    for item in options:
        components[root(item[0][0])].append(item)
    for key in sorted(components):
        yield components.pop(key), requirements[key]


def _exact(options, need, incumbent, budget):
    """Branch on the rarest remaining word, bounding work by search nodes."""
    by_word = defaultdict(set)
    costs = {}
    hits = {}
    for words, note in options:
        costs[note.note_id] = note.cost
        hits[note.note_id] = words
        for word in words:
            by_word[word].add(note.note_id)

    def score(ids):
        totals = tuple(map(sum, zip(*(costs[nid] for nid in ids))))
        return len(ids), totals, tuple(sorted(ids))

    best = score(incumbent)

    def visit(remaining, available, chosen):
        nonlocal budget, best
        if not remaining:
            best = min(best, score(chosen))
            return
        if len(chosen) >= best[0] or budget <= 0:
            return
        budget -= 1
        word = min(
            remaining, key=lambda w: (len(by_word[w] & available) - remaining[w], w)
        )
        candidates = by_word[word] & available
        if len(candidates) < remaining[word]:
            return
        # Exclude earlier siblings to avoid enumerating permutations of a cover.
        for nid in sorted(candidates, key=lambda i: (-len(hits[i]), costs[i], i)):
            if budget <= 0:
                return
            available.remove(nid)
            rest = remaining.copy()
            for w in hits[nid]:
                if w in rest:
                    rest[w] -= 1
                    if not rest[w]:
                        del rest[w]
            visit(rest, available.copy(), chosen + [nid])

    visit(need, set(costs), [])
    return set(best[2]), budget


def select(
    notes: Iterable[Candidate], minimum: int = 1, *, search_budget: int = 20000
) -> Selection:
    """Cover each available word on min(minimum, available) distinct notes."""
    if type(minimum) is not int or minimum < 1:
        raise ValueError("minimum_coverage must be a positive integer")
    if not isinstance(notes, Sequence):
        notes = tuple(notes)
    if len({n.note_id for n in notes}) != len(notes):
        raise ValueError("Duplicate note IDs in frequency selection")
    available = Counter(w for note in notes for w in note.words)
    mandatory = set()
    keep = set()
    retained = Counter()
    for note in notes:
        if any(available[w] <= minimum for w in note.words):
            mandatory.add(note.note_id)
        if note.protected or note.note_id in mandatory:
            keep.add(note.note_id)
            retained.update(note.words)
    need = {
        w: minimum - retained[w]
        for w in available
        if retained[w] < min(minimum, available[w])
    }

    exact = True
    if need:
        # Equivalent residual coverage needs at most k representatives.
        groups = defaultdict(list)
        for note in notes:
            if note.note_id not in keep:
                words = tuple(w for w in note.words if w in need)
                if words:
                    groups[words].append(note)
        options = [
            (words, note)
            for words, group in groups.items()
            for note in heapq.nsmallest(
                max(need[w] for w in words), group, key=lambda n: (n.cost, n.note_id)
            )
        ]
        del groups
        for component, requirements in _components(options, need):
            chosen = _greedy(component, requirements)
            # Independent components have additive costs and coverage constraints.
            if len(component) == 1:
                keep.update(chosen)
                continue
            if len(component) <= 120 and len(requirements) <= 100 and search_budget:
                chosen, search_budget = _exact(
                    component, requirements, chosen, search_budget
                )
                exact &= search_budget > 0
            else:
                exact = False
            keep.update(chosen)

    retained = Counter(w for note in notes if note.note_id in keep for w in note.words)
    if any(retained[w] < min(minimum, count) for w, count in available.items()):
        raise ValueError("Selection lost available vocabulary coverage")
    return Selection(frozenset(keep), frozenset(mandatory), available, retained, exact)
