select * from {{ ref('gld_quality_issues') }}
where issue_code = 'sequence_mismatch'
