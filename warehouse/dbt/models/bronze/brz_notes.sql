select * from {{ source('anki', 'anki_notes') }}
