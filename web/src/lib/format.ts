const number = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 0 });
const precise = new Intl.NumberFormat("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const dateFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const monthFmt = new Intl.DateTimeFormat("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
const stampFmt = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
});

export const czk = (v: number | null | undefined) => (v == null ? "–" : `${number.format(v)} CZK`);
export const czk2 = (v: number | null | undefined) => (v == null ? "–" : `${precise.format(v)} CZK`);
export const int = (v: number | null | undefined) => (v == null ? "–" : number.format(v));
export const pct = (v: number | null | undefined, digits = 1) =>
  v == null ? "–" : `${(v * 100).toFixed(digits)}%`;
export const signed = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${precise.format(Math.abs(v))}`;
export const date = (v: string | null | undefined) => (v ? dateFmt.format(new Date(`${v.slice(0, 10)}T00:00:00Z`)) : "–");
export const month = (v: string) => monthFmt.format(new Date(`${v.slice(0, 7)}-01T00:00:00Z`));
export const stamp = (v: string | null | undefined) => (v ? stampFmt.format(new Date(v)) : "–");

export const STATUS_LABEL: Record<string, string> = {
  open: "Open",
  in_review: "In review",
  escalated: "Escalated",
  closed: "Closed",
  reported: "Reported",
};

export const ACTION_LABEL: Record<string, string> = {
  claim: "Claim",
  release: "Release to queue",
  close: "Close, no further action",
  escalate: "Escalate to compliance",
  report: "File suspicious activity report",
  decline: "Close without a report",
  reopen: "Reopen",
};

export const ACTION_PAST: Record<string, string> = {
  claim: "claimed",
  release: "released",
  close: "closed",
  escalate: "escalated",
  report: "reported",
  decline: "closed without a report",
  reopen: "reopened",
};

export const sentence = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** The monitoring rules write raw figures ("credit of 67833.00 CZK"); group and round them for reading. */
export const reason = (text: string) =>
  sentence(text.replace(/\d+(?:\.\d+)?/g, (n) => (Number(n) >= 1000 ? number.format(Math.round(Number(n))) : n)));
