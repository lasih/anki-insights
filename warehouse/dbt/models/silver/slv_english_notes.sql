select * from {{ ref('slv_notes') }} where language = 'english'
