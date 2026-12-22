import { Link } from "react-router-dom";
import { STATUS_LABEL } from "../lib/format";

export function StatusPill({ status }: { status: string }) {
  return <span className={`pill ${status}`}>{STATUS_LABEL[status] ?? status}</span>;
}

export function Band({ band }: { band: string }) {
  return (
    <span className={`band ${band}`} aria-label={`Risk band ${band}`}>
      {band}
    </span>
  );
}

export function Pager({
  page,
  pageSize,
  total,
  onPage,
  noun = "rows",
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (p: number) => void;
  noun?: string;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const first = total === 0 ? 0 : (page - 1) * pageSize + 1;
  return (
    <div className="table-foot">
      <span>
        {first}–{Math.min(page * pageSize, total)} of {total.toLocaleString("en-GB")} {noun}
      </span>
      <span style={{ display: "flex", gap: 6 }}>
        <button type="button" onClick={() => onPage(page - 1)} disabled={page <= 1}>
          Previous
        </button>
        <button type="button" onClick={() => onPage(page + 1)} disabled={page >= pages}>
          Next
        </button>
      </span>
    </div>
  );
}

export function Figure({
  label,
  value,
  note,
  attention,
  href,
}: {
  label: string;
  value: string;
  note?: string;
  attention?: boolean;
  href?: string;
}) {
  const body = (
    <>
      <span className="label">{label}</span>
      <span className="value">{value}</span>
      {note && <span className="note">{note}</span>}
    </>
  );
  const cls = `figure${attention ? " attention" : ""}`;
  return href ? (
    <Link className={cls} to={href}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}
