with notes as (
    select * from {{ ref('slv_notes') }}
), coverage as (
    select * from {{ ref('gld_phrase_coverage') }}
), translations as (
    select * from {{ ref('gld_phrase_translations') }}
), issues as (
    {% for field in ['note_type', 'deck_name', 'front', 'back', 'hanzi_key', 'pinyin', 'english'] %}
    select
        n.*, 'missing_{{ 'hanzi' if field == 'hanzi_key' else 'english_field' if field == 'english' else field }}' as issue_code,
        '{{ field }} must not be blank' as detail
    from notes n
    where {{ field }} is null
    {% if field in ['pinyin', 'english'] %}and language = 'mandarin'{% endif %}
    union all
    {% endfor %}
    {% for lang in ['mandarin', 'english', 'indonesian'] %}
    select n.*, 'missing_{{ lang }}' as issue_code,
        'No {{ lang }} note for this hanzi' as detail
    from notes n inner join coverage c using (hanzi_key)
    where c.{{ lang }}_count = 0
    union all
    select n.*, 'duplicate_{{ lang }}' as issue_code,
        'Multiple {{ lang }} notes share this normalized hanzi' as detail
    from notes n inner join coverage c using (hanzi_key)
    where c.{{ lang }}_count > 1 and n.language = '{{ lang }}'
    union all
    {% endfor %}
    select n.*, 'tag_mismatch' as issue_code,
        'Existing tag sets disagree across the notes with this hanzi' as detail
    from notes n inner join coverage c using (hanzi_key)
    where not c.tags_match
    union all
    {% for expected, actual, language, code in [
        ('mandarin_english', 'english_front', 'english', 'english_translation_mismatch'),
        ('mandarin_english', 'indonesian_back', 'indonesian', 'english_translation_mismatch'),
        ('mandarin_back', 'indonesian_front', 'indonesian', 'indonesian_translation_mismatch'),
        ('mandarin_back', 'english_back', 'english', 'indonesian_translation_mismatch')
    ] %}
    select n.*, '{{ code }}' as issue_code,
        '{{ expected }} <> {{ actual }}: ' || coalesce(p.{{ expected }}, '<blank>')
        || ' <> ' || coalesce(p.{{ actual }}, '<blank>') as detail
    from notes n inner join translations p using (hanzi_key)
    where p.{{ expected }} is distinct from p.{{ actual }}
        and n.language in ('mandarin', '{{ language }}')
    union all
    {% endfor %}
    select n.*, 'sequence_mismatch' as issue_code,
        'Sequence must agree across all three notes for this hanzi' as detail
    from notes n inner join translations p using (hanzi_key)
    where p.sequence is distinct from p.english_sequence
        or p.sequence is distinct from p.indonesian_sequence
    union all
    select n.*, 'pinyin_error' as issue_code,
        'Pronunciation generation failed; rerun anki-warehouse sync to verify the fix' as detail
    from notes n
    where language = 'mandarin' and list_contains(
        regexp_split_to_array(coalesce(raw_tags, ''), '\s+'),
        'anki_insights::quality::pinyin_error'
    )
    union all
    select n.*, 'invalid_language' as issue_code, 'Unexpected language' as detail
    from notes n
    where language is null or language not in ('mandarin', 'english', 'indonesian')
    union all
    select n.*, 'wrong_note_type' as issue_code, 'Mandarin requires 中文; English and Indonesian require Lang' as detail
    from notes n
    where (language = 'mandarin' and note_type <> '中文')
        or (language in ('english', 'indonesian') and note_type <> 'Lang')
)
select
    language, hanzi_key, deck_name, note_id, source_file, source_line,
    issue_code, 'anki_insights::quality::' || issue_code as issue_tag, detail
from issues
