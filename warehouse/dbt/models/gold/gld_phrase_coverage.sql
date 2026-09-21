with counts as (
    select
        hanzi_key,
        count(*) filter (where language = 'mandarin') as mandarin_count,
        count(*) filter (where language = 'english') as english_count,
        count(*) filter (where language = 'indonesian') as indonesian_count,
        count(distinct tags) as tag_set_count
    from {{ ref('slv_notes') }}
    where hanzi_key is not null
    group by hanzi_key
)
select
    *,
    mandarin_count = 1 and english_count = 1 and indonesian_count = 1 as is_complete,
    tag_set_count = 1 as tags_match
from counts
