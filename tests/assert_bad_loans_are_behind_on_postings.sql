{{ config(severity='warn') }}
-- The bank's loan status and its own postings should agree: a loan marked B or D (not repaid, in arrears) should
-- be short of installments. Warns rather than fails: a mismatch is a reconciliation exception to review.
select loan_id, status_code, installments_due, installments_paid
from {{ ref('rec_loan_repayments') }}
where is_bad and installments_short <= 0
