select * from {{ ref('gld_quality_issues') }}
where issue_code in ('english_translation_mismatch', 'indonesian_translation_mismatch')
