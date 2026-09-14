from anki_insights.anki import AnkiClient
from anki_insights.normalization import Lexeme, learning_text


def note(note_id, front="", back=""):
    return {
        "noteId": note_id,
        "fields": {"Front": {"value": front}, "Back": {"value": back}},
    }


class MemoryAnki(AnkiClient):
    def __init__(self):
        super().__init__()
        self.notes = []
        self.queries = []
        self.tags = []
        self.removed_tags = []
        self.created = []
        self.decks = []
        self.create_results = None

    def find_notes(self, query):
        self.queries.append(query)
        return [note["noteId"] for note in self.notes]

    def get_notes(self, note_ids):
        return [note for note in self.notes if note["noteId"] in note_ids]

    def add_tags(self, note_ids, tag):
        if note_ids:
            self.tags.append((note_ids, tag))

    def remove_tags(self, note_ids, tags):
        if note_ids:
            self.removed_tags.append((note_ids, tags))

    def create_deck(self, name):
        self.decks.append(name)

    def add_notes(self, notes):
        start = len(self.created)
        self.created.extend(notes)
        return (
            self.create_results[start : start + len(notes)]
            if self.create_results is not None
            else list(range(101 + start, 101 + start + len(notes)))
        )


class DummyTokenizer:
    def tokenize(self, text: str):
        return set(text.lower().split())


class ExampleNormalizer:
    profile = {"strategy": "test", "language": "id"}
    mapping = {
        "menjual": Lexeme("menjual", "jual", "jual", "Voice=Act"),
        "dijual": Lexeme("dijual", "jual", "jual", "Voice=Pass"),
        "makanan": Lexeme("makanan", "makanan", "makan"),
        "belajar": Lexeme("belajar", "belajar", "ajar"),
        "pelajaran": Lexeme("pelajaran", "pelajaran", "ajar"),
    }

    def analyze_many(self, texts):
        for text in texts:
            yield sorted(
                {
                    self.mapping.get(form, Lexeme(form, form, form))
                    for form in learning_text(text).lower().split()
                }
            )
