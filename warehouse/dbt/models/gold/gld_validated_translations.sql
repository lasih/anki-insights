select p.*
from {{ ref('gld_phrase_translations') }} p
where not exists (
    select 1 from {{ ref('gld_quality_issues') }} q
    where q.hanzi_key = p.hanzi_key
)
