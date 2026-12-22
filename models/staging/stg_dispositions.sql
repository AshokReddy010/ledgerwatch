select
    cast(disp_id as integer) as disposition_id,
    cast(client_id as integer) as client_id,
    cast(account_id as integer) as account_id,
    lower(type) as role  -- owner or disponent (an authorised user who may not take a loan)
from {{ source('bank', 'disp') }}
