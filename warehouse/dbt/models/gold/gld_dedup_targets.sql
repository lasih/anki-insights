-- Mandarin owns this workflow tag. Ambiguous or absent parents give no authority
-- to change a translation's dedup state; the cardinality tests flag those cases.
select
    n.language, n.hanzi_key, n.note_id, n.source_file, n.source_line,
    m.token_duplicate as should_have_token_duplicate
from {{ ref('slv_notes') }} n
inner join {{ ref('gld_phrase_coverage') }} c using (hanzi_key)
inner join {{ ref('slv_mandarin_notes') }} m using (hanzi_key)
where n.language in ('english', 'indonesian') and c.mandarin_count = 1
