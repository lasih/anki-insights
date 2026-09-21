with expected(language) as (values ('mandarin'), ('english'), ('indonesian'))
select e.language
from expected e
where not exists (
    select 1 from {{ ref('slv_notes') }} n where n.language = e.language
)
