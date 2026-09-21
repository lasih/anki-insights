import json

import pytest

from anki_insights.warehouse import load_warehouse
from anki_insights.warehouse.bronze import DECKS
from anki_insights.warehouse.normalization import ISSUE_PREFIX

from .conftest import dbt, triple, write_export

duckdb = pytest.importorskip("duckdb")


def test_medallion_build_normalizes_hanzi_and_matches_existing_tags(tmp_path, project):
    rows = triple()
    rows["mandarin"][0][0] = "你 好！"
    rows["english"][0][2] = "<b>你好</b>"
    rows["indonesian"] = (rows["indonesian"][0], "🦈 💎 " + ISSUE_PREFIX + "old_issue")
    exports = [
        write_export(tmp_path / f"{lang}.txt", lang, [row])
        for lang, row in rows.items()
    ]
    database = tmp_path / "valid.duckdb"
    load_warehouse(exports, database)
    result = dbt(project, database, "build")
    assert result.returncode == 0, result.stdout + result.stderr
    with duckdb.connect(str(database), read_only=True) as connection:
        assert connection.sql(
            "select hanzi_key, is_complete, tags_match from gold.phrase_coverage"
        ).fetchall() == [("你好", True, True)]
        assert connection.sql(
            "select hanzi_key, pinyin, english_front, indonesian_front from gold.validated_translations"
        ).fetchall() == [("你好", "ni3 hao3", "Hello", "Halo")]
        assert connection.sql("select count(*) from gold.note_flags").fetchone() == (0,)
        assert connection.sql(
            "select raw_hanzi from silver.notes where language = 'english'"
        ).fetchone() == ("<b>你好</b>",)
        assert connection.sql(
            "select table_type from information_schema.tables where table_schema='silver' and table_name='notes'"
        ).fetchone() == ("BASE TABLE",)


def test_failures_expose_specific_per_note_flags(tmp_path, project):
    rows = {lang: [] for lang in DECKS}
    for key in ["完整", "缺少", "重复", "孤立", "冲突", "空白", "拼音", "标签", "重源"]:
        for lang, (fields, tags) in triple(key).items():
            if (key, lang) in {("缺少", "english"), ("孤立", "mandarin")}:
                continue
            if (key, lang) == ("空白", "english"):
                fields[2] = "<br> ？！"
            if (key, lang) == ("冲突", "english"):
                fields[0] = "Different"
            if (key, lang) == ("拼音", "mandarin"):
                fields[1] = " "
            if (key, lang) == ("标签", "indonesian"):
                tags = "💎"
            if (key, lang) == ("重复", "mandarin"):
                tags += " token_duplicate"
            rows[lang].append((fields, tags))
            if (key, lang) == ("重源", "mandarin"):
                rows[lang].append((fields.copy(), tags))
            if (key, lang) == ("重复", "indonesian"):
                rows[lang].append(([fields[0], fields[1], "重 复！"], tags))
    exports = [
        write_export(tmp_path / f"{lang}.txt", lang, values)
        for lang, values in rows.items()
    ]
    database = tmp_path / "broken.duckdb"
    load_warehouse(exports, database)
    result = dbt(project, database, "run")
    assert result.returncode == 0, result.stdout + result.stderr
    result = dbt(project, database, "test")
    assert result.returncode == 1, result.stdout + result.stderr
    results = json.loads((project / "target/run_results.json").read_text())["results"]
    assert {
        r["unique_id"].split(".")[-1] for r in results if r["status"] == "fail"
    } == {
        "hanzi_cardinality",
        "existing_tags_match",
        "translation_text_matches",
        "required_fields",
    }
    with duckdb.connect(str(database)) as connection:
        assert connection.sql(
            "select hanzi_key from gold.validated_translations"
        ).fetchall() == [("完整",)]

        def flagged(code):
            return connection.execute(
                "select language, hanzi_key from gold.note_flags where issue_tag = ? order by language",
                [ISSUE_PREFIX + code],
            ).fetchall()

        assert flagged("duplicate_indonesian") == [
            ("indonesian", "重复"),
            ("indonesian", "重复"),
        ]
        assert len(flagged("tag_mismatch")) == 3
        assert flagged("english_translation_mismatch") == [
            ("english", "冲突"),
            ("mandarin", "冲突"),
        ]
        assert flagged("missing_hanzi") == [("english", None)]
        assert flagged("missing_mandarin") == [
            ("english", "孤立"),
            ("indonesian", "孤立"),
        ]
        assert connection.sql(
            "select count(*) from gold.dedup_targets where hanzi_key in ('孤立', '重源')"
        ).fetchone() == (0,)
        assert connection.sql(
            "select count(*) from gold.dedup_targets where hanzi_key = '重复' and should_have_token_duplicate"
        ).fetchone() == (3,)
        connection.execute("delete from bronze.anki_notes")
    result = dbt(project, database, "run")
    assert result.returncode == 0, result.stdout + result.stderr
    result = dbt(project, database, "test", "--select", "all_languages_present")
    assert result.returncode == 1, result.stdout + result.stderr
