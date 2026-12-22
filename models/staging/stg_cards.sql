select
    cast(card_id as integer) as card_id,
    cast(disp_id as integer) as disposition_id,
    type as card_type,  -- junior, classic, gold
    {{ yymmdd_to_date('issued') }} as issued_on
from {{ source('bank', 'card') }}
