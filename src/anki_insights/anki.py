import json
from urllib.error import URLError
from urllib.request import Request, urlopen


class AnkiError(Exception):
    pass


def call(action, **params):
    payload = json.dumps({"action": action, "version": 6, "params": params}).encode()
    try:
        with urlopen(
            Request(
                "http://127.0.0.1:8765", payload, {"Content-Type": "application/json"}
            ),
            timeout=60,
        ) as response:
            result = json.load(response)
    except (OSError, URLError, ValueError) as exc:
        raise AnkiError(
            f"Cannot reach AnkiConnect. Check that Anki is open and AnkiConnect "
            f"is enabled on port 8765. {exc}"
        ) from exc
    if not isinstance(result, dict) or "error" not in result or "result" not in result:
        raise AnkiError(f"{action}: invalid response from AnkiConnect")
    if result["error"] is not None:
        raise AnkiError(f"{action}: {result['error']}")
    return result["result"]


def batches(items, size=500):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def update_fields(updates):
    """Request v6 replies for every action so failures cannot look like success."""
    for group in batches(updates, size=50):
        if len(group) == 1:
            call("updateNoteFields", note=group[0])
            continue
        actions = [
            {"action": "updateNoteFields", "version": 6, "params": {"note": note}}
            for note in group
        ]
        replies = call("multi", actions=actions)
        if not isinstance(replies, list) or len(replies) != len(group):
            raise AnkiError(
                "Incomplete field update response. Check Anki and preview again."
            )
        for note, reply in zip(group, replies, strict=True):
            if not isinstance(reply, dict) or not {"error", "result"} <= reply.keys():
                raise AnkiError(
                    f"Unconfirmed field update for note {note['id']}. Check Anki and preview again."
                )
            if reply["error"] is not None:
                raise AnkiError(
                    f"Field update failed for note {note['id']}: {reply['error']}. "
                    "Other updates may have succeeded. Preview again."
                )


def note_tags(note, deck):
    tags = note.get("tags")
    if not isinstance(tags, (list, tuple)) or not all(
        isinstance(tag, str) for tag in tags
    ):
        raise AnkiError(f"Invalid tags on note {note['noteId']} in {deck}")
    return tags


def _ids(values, action):
    if not isinstance(values, list) or not all(
        type(value) is int and value > 0 for value in values
    ):
        raise AnkiError(f"{action}: expected a list of Anki IDs")
    return values


def field_value(note, name):
    fields = note.get("fields")
    if not isinstance(fields, dict) or name not in fields:
        raise ValueError(f"Note {note['noteId']} is missing field {name}")
    field = fields[name]
    if not isinstance(field, dict) or not isinstance(field.get("value"), str):
        raise AnkiError(f"Invalid {name} field on note {note['noteId']}")
    return field["value"]


def _cards_in_deck(deck, group):
    # findCards includes subdecks. Every returned card needs one exact owner.
    by_deck = call("getDecks", cards=group)
    if not isinstance(by_deck, dict):
        raise AnkiError(f"Invalid deck data for {deck}. Retry the operation.")
    returned = [cid for ids in by_deck.values() for cid in _ids(ids, "getDecks")]
    if len(returned) != len(group) or set(returned) != set(group):
        raise AnkiError(f"Incomplete card data for {deck}. Retry the operation.")
    return by_deck.get(deck, [])


def _deck_query(deck):
    escaped = deck.replace("\\", "\\\\").replace('"', '\\"')
    return f'deck:"{escaped}"'


def confirmed_model(deck, reported, expected, note_ids):
    """Some exports leave a stale suffixed name in notesInfo. Verify the actual model ID."""
    models = call("modelNamesAndIds")
    if not isinstance(models, dict) or reported in models:
        return False
    mid = models.get(expected)
    if type(mid) is not int or mid <= 0:
        return False
    matching = call("findNotes", query=f"{_deck_query(deck)} mid:{mid}")
    return bool(note_ids) and note_ids.issubset(_ids(matching, "findNotes"))


def iter_notes_in_deck(deck):
    """Read exact-deck notes oldest first without rendering or retaining every card."""
    ids = _ids(call("findCards", query=_deck_query(deck)), "findCards")
    selected_cards, note_ids = set(), set()
    for group in batches(ids):
        cards = _cards_in_deck(deck, group)
        if cards:
            selected_cards.update(cards)
            note_ids.update(_ids(call("cardsToNotes", cards=cards), "cardsToNotes"))

    del ids
    if not selected_cards and deck not in call("deckNames"):
        raise AnkiError(
            f"Deck {deck!r} does not exist in Anki. Check the workflow and active profile."
        )
    ordered = sorted(note_ids)
    del note_ids
    for group in batches(ordered):
        batch = call("notesInfo", notes=group)
        if (
            not isinstance(batch, list)
            or len(batch) != len(group)
            or any(
                not isinstance(n, dict) or type(n.get("noteId")) is not int
                for n in batch
            )
            or {n["noteId"] for n in batch} != set(group)
        ):
            raise AnkiError(f"Incomplete note data for {deck}. Retry the operation.")
        for note in sorted(batch, key=lambda n: n["noteId"]):
            cards = _ids(note.get("cards"), "notesInfo")
            if not cards or len(cards) != len(set(cards)):
                raise AnkiError(
                    f"Invalid card data for note {note['noteId']} in {deck}."
                )
            if not selected_cards.issuperset(cards):
                raise AnkiError(
                    f"Note {note['noteId']} has cards outside {deck}; tags and fields belong to the whole note. Move its cards into one deck before processing."
                )
            selected_cards.difference_update(cards)
            yield note
    if selected_cards:
        raise AnkiError(f"Incomplete note data for {deck}. Retry the operation.")


def notes_in_deck(deck):
    return list(iter_notes_in_deck(deck))


def reviewed_cards(deck):
    """Use one search instead of downloading card rendering and review logs."""
    ids = call("findCards", query=f"{_deck_query(deck)} prop:reps>0")
    return set(_ids(ids, "findCards"))
