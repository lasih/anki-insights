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
        raise AnkiError(f"Cannot reach AnkiConnect: {exc}") from exc
    if result.get("error"):
        raise AnkiError(f"{action}: {result['error']}")
    return result["result"]


def batches(items, size=500):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def notes_in_deck(deck):
    escaped = deck.replace("\\", "\\\\").replace('"', '\\"')
    ids = call("findCards", query=f'deck:"{escaped}"')
    cards = [card for group in batches(ids) for card in call("cardsInfo", cards=group)]
    ids = sorted({card["note"] for card in cards if card["deckName"] == deck})
    notes = [note for group in batches(ids) for note in call("notesInfo", notes=group)]
    selected_cards = {card["cardId"] for card in cards if card["deckName"] == deck}
    for note in notes:
        if not set(note["cards"]).issubset(selected_cards):
            raise AnkiError(
                f"Note {note['noteId']} has cards outside {deck}; tags and fields belong to the whole note. Move its cards into one deck before processing."
            )
    return notes
