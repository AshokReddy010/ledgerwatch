import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";
import { api, ApiError, unwrap, type S } from "../api/client";
import { ACTION_LABEL, ACTION_PAST, stamp, STATUS_LABEL } from "../lib/format";
import { StatusPill } from "./Bits";

const NEEDS_NOTE = new Set(["close", "escalate", "report", "decline", "reopen"]);
const MIN_NOTE = 20;
const PROMPT: Record<string, string> = {
  close: "Why does this need no further action? Name the evidence you relied on.",
  escalate: "What makes this suspicious? Compliance will read this first.",
  report: "What goes in the report to the Financial Analytical Unit?",
  decline: "Why is no report needed?",
  reopen: "Why does this case need another look?",
};
type Action = "claim" | "release" | "close" | "escalate" | "report" | "decline" | "reopen";

export function CasePanel({ alertId, detail }: { alertId: string; detail: S["AlertDetail"] }) {
  const qc = useQueryClient();
  const noteId = useId();
  const [pending, setPending] = useState<Action | null>(null);
  const [note, setNote] = useState("");
  const [done, setDone] = useState<string | null>(null);
  const c = detail.case;

  const act = useMutation({
    mutationFn: (body: { action: Action; note?: string }) =>
      unwrap(
        api.POST("/api/alerts/{alert_id}/actions", {
          params: { path: { alert_id: alertId } },
          body: { action: body.action, version: c.version, note: body.note ?? null },
        }),
      ),
    onSuccess: (_, body) => {
      setDone(`Case ${ACTION_PAST[body.action]}.`);
      setPending(null);
      setNote("");
      qc.invalidateQueries({ queryKey: ["alert", alertId] });
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 409) qc.invalidateQueries({ queryKey: ["alert", alertId] });
    },
  });

  function start(action: Action) {
    setDone(null);
    act.reset();
    if (NEEDS_NOTE.has(action)) setPending(action);
    else act.mutate({ action });
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (pending && note.trim().length >= MIN_NOTE) act.mutate({ action: pending, note: note.trim() });
  }

  const actions = c.allowed_actions as Action[];
  return (
    <section className="panel case-panel" aria-labelledby="case-h">
      <header>
        <h2 id="case-h">Case</h2>
        <StatusPill status={c.status} />
      </header>
      <dl className="facts">
        <dt>Owner</dt>
        <dd>{c.owner_name ?? "Unassigned"}</dd>
        {c.updated_at && (<><dt>Last change</dt><dd>{stamp(c.updated_at)}</dd></>)}
        {c.note && (<><dt>Reason</dt><dd>{c.note}</dd></>)}
      </dl>

      {done && <div className="notice success" role="status">{done}</div>}
      {act.error && <div className="notice error" role="alert">{(act.error as Error).message}</div>}

      {pending ? (
        <form className="case-actions" onSubmit={submit}>
          <label htmlFor={noteId}>
            {ACTION_LABEL[pending]}
            <span className="muted" style={{ fontWeight: 400 }}>{PROMPT[pending]}</span>
          </label>
          <textarea id={noteId} value={note} onChange={(e) => setNote(e.target.value)} maxLength={2000} autoFocus
            aria-describedby={`${noteId}-count`} />
          <span id={`${noteId}-count`} className="muted" style={{ fontSize: "var(--step--1)" }}>
            {note.trim().length < MIN_NOTE ? `At least ${MIN_NOTE - note.trim().length} more characters` : "Ready to submit"}
          </span>
          <div className="row">
            <button type="submit" className={pending === "report" ? "danger" : "primary"}
              disabled={note.trim().length < MIN_NOTE || act.isPending}>
              {ACTION_LABEL[pending]}
            </button>
            <button type="button" onClick={() => { setPending(null); act.reset(); }}>Cancel</button>
          </div>
        </form>
      ) : actions.length ? (
        <div className="case-actions">
          <div className="row">
            {actions.map((a) => (
              <button key={a} type="button" className={a === "claim" || a === "close" ? "primary" : a === "report" ? "danger" : ""}
                onClick={() => start(a)} disabled={act.isPending}>
                {ACTION_LABEL[a]}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <p className="muted" style={{ fontSize: "var(--step--1)" }}>
          {c.status === "in_review"
            ? `${c.owner_name} is working this case.`
            : c.status === "escalated"
              ? "Waiting for a compliance officer who did not escalate it."
              : `Nothing for you to do on a ${STATUS_LABEL[c.status]?.toLowerCase()} case.`}
        </p>
      )}

      <div>
        <h3>History</h3>
        {detail.events.length ? (
          <ol className="timeline" style={{ marginTop: 10 }}>
            {detail.events.map((e, i) => (
              <li key={i}>
                <strong>{e.actor_name}</strong> {ACTION_PAST[e.action] ?? e.action} it
                <span className="muted"> · {stamp(e.at)}</span>
                {e.note && <div className="note">{e.note}</div>}
              </li>
            ))}
          </ol>
        ) : (
          <p className="muted" style={{ fontSize: "var(--step--1)", marginTop: 6 }}>No one has touched this alert yet.</p>
        )}
      </div>
    </section>
  );
}
