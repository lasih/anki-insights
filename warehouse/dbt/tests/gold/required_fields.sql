select * from {{ ref('gld_quality_issues') }}
where issue_code in (
    'missing_note_type', 'missing_deck_name', 'missing_front', 'missing_back',
    'missing_hanzi', 'missing_pinyin', 'missing_english_field', 'invalid_language',
    'wrong_note_type', 'pinyin_error'
)
