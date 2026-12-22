-- Interest rounding moves recorded balances by tenths of a crown; the largest drift in the data is 2.8 CZK.
-- Anything beyond 3 CZK is not rounding: fail and investigate.
select account_id, posted_on, drift_czk
from {{ ref('rec_ledger_daily') }}
where abs(drift_czk) > 3
