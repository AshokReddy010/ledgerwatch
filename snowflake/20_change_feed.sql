-- The daily change feed. History up to November 1998 is loaded in bulk; December 1998 arrives as one file per
-- business day. A task copies new files into a landing table, a stream captures the new rows, and a second task
-- merges them into RAW.TRANS. dbt's incremental fct_transactions then picks them up.
--
-- The tasks are created suspended and run on demand (EXECUTE TASK) from CI, to spend credits only when needed;
-- ALTER TASK ... RESUME would run them on the schedule shown.

use role ledgerwatch_loader;
use schema ledgerwatch.ops;

create table if not exists trans_landing like ledgerwatch.raw.trans;

create stream if not exists trans_landing_stream on table trans_landing append_only = true
    comment = 'New postings landed from the daily files, not yet merged into RAW.TRANS';

create task if not exists ingest_daily_files
    warehouse = ledgerwatch_wh
    schedule = 'USING CRON 0 6 * * * Europe/Prague'
    comment = 'Copy any new daily posting files from the stage into the landing table'
as
    copy into trans_landing
    from (select $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, metadata$filename, current_timestamp()
          from @ledgerwatch.raw.bank_files/feed/)
    file_format = (format_name = 'LEDGERWATCH.RAW.BANK_ASC')
    on_error = abort_statement;

create task if not exists merge_daily_postings
    warehouse = ledgerwatch_wh
    comment = 'Merge newly landed postings into RAW.TRANS; idempotent on trans_id'
    after ingest_daily_files
    when system$stream_has_data('LEDGERWATCH.OPS.TRANS_LANDING_STREAM')
as
    merge into ledgerwatch.raw.trans as t
    using (
        select * from trans_landing_stream
        qualify row_number() over (partition by "TRANS_ID" order by "_LOADED_AT" desc) = 1
    ) as s
    on t."TRANS_ID" = s."TRANS_ID"
    when not matched then insert values (
        s."TRANS_ID", s."ACCOUNT_ID", s."DATE", s."TYPE", s."OPERATION", s."AMOUNT", s."BALANCE", s."K_SYMBOL",
        s."BANK", s."ACCOUNT", s."_SOURCE_FILE", s."_LOADED_AT");
