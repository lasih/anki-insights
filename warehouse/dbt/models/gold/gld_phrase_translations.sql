select
    c.hanzi_key,
    m.sequence,
    try_cast(m.sequence as bigint) as sequence_number,
    e.sequence as english_sequence,
    i.sequence as indonesian_sequence,
    m.front as mandarin_front,
    m.back as mandarin_back,
    m.pinyin,
    m.token_duplicate,
    m.english as mandarin_english,
    e.front as english_front,
    e.back as english_back,
    i.front as indonesian_front,
    i.back as indonesian_back,
    m.tags as mandarin_tags,
    e.tags as english_tags,
    i.tags as indonesian_tags,
    c.tags_match
from {{ ref('gld_phrase_coverage') }} c
inner join {{ ref('slv_mandarin_notes') }} m using (hanzi_key)
inner join {{ ref('slv_english_notes') }} e using (hanzi_key)
inner join {{ ref('slv_indonesian_notes') }} i using (hanzi_key)
where c.is_complete
