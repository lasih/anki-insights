from anki_warehouse.normalization import (
    business_tags,
    clean_text,
    has_token_duplicate,
    normalize_hanzi,
)


def model(dbt, session):
    dbt.config(materialized="table")
    source = dbt.ref("brz_notes")
    # Python performs Unicode/HTML parsing once; the persisted table needs no UDFs
    # when queried from another DuckDB client. No pandas dependency is required.
    for name, function, parameters in [
        ("warehouse_text", clean_text, ["VARCHAR", "BOOLEAN"]),
        ("warehouse_hanzi", normalize_hanzi, ["VARCHAR", "BOOLEAN"]),
        ("warehouse_tags", business_tags, ["VARCHAR"]),
    ]:
        session.create_function(
            name, function, parameters, "VARCHAR", null_handling="special"
        )
    session.create_function(
        "warehouse_dedup",
        has_token_duplicate,
        ["VARCHAR"],
        "BOOLEAN",
        null_handling="special",
    )
    return source.project("""
        language, nullif(trim(note_type), '') as note_type,
        nullif(trim(deck_name), '') as deck_name,
        warehouse_text(front, is_html) as front,
        warehouse_text(back, is_html) as back,
        warehouse_hanzi(hanzi, is_html) as hanzi_key,
        warehouse_text(pinyin, is_html) as pinyin,
        warehouse_text(english, is_html) as english,
        nullif(trim(sequence), '') as sequence,
        warehouse_tags(tags) as tags,
        warehouse_dedup(tags) as token_duplicate,
        front as raw_front, back as raw_back, hanzi as raw_hanzi,
        pinyin as raw_pinyin, english as raw_english, tags as raw_tags, sequence as raw_sequence,
        source_file, source_line, is_html, note_id, loaded_at
    """)
