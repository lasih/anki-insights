select distinct
    language, hanzi_key, note_id, source_file, source_line, issue_tag
from {{ ref('gld_quality_issues') }}
