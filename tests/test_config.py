import pytest

from anki_insights.config import load_profiles


def test_profiles_resolve_paths_relative_to_config(tmp_path):
    config = tmp_path / "insights.toml"
    config.write_text(
        '[profiles.mandarin]\ninput="notes.json"\nlanguage="zh"\nreference="known.json"\n'
    )
    profile = load_profiles(config)[0]
    assert profile.input_path == tmp_path / "notes.json"
    assert profile.reference == tmp_path / "known.json"
    assert profile.output_dir == tmp_path / "reports/mandarin"


@pytest.mark.parametrize(
    "data",
    [
        "",
        '[profiles.en]\ninput="a"\ndeck="b"',
        '[profiles.en]\ndeck="a"\nmax_words=0',
        '[profiles.en]\ndeck="a"\nunknown=true',
        '[profiles.en]\ndeck="a"\nfield=3',
        '[profiles.a]\ninput="a"\noutput_dir="same"\n[profiles.b]\ninput="b"\noutput_dir="same"',
    ],
)
def test_bad_profiles_rejected(tmp_path, data):
    path = tmp_path / "config.toml"
    path.write_text(data)
    with pytest.raises(ValueError):
        load_profiles(path)
