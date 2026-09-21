select * from {{ ref('gld_quality_issues') }}
where issue_code in (
    'missing_mandarin', 'missing_english', 'missing_indonesian',
    'duplicate_mandarin', 'duplicate_english', 'duplicate_indonesian'
)
