import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, unwrap } from "../api/client";
import { Pager, StatusPill } from "../components/Bits";
import { Empty, QueryView } from "../components/States";
import { ACTION_PAST, stamp } from "../lib/format";
import { usePersona } from "../lib/session";

export default function Audit() {
  const persona = usePersona();
  const [tab, setTab] = useState<"cases" | "access">("cases");
  const [page, setPage] = useState(1);
  const allowed = persona.role === "compliance";
  const cases = useQuery({
    queryKey: ["audit-cases", page],
    queryFn: () => unwrap(api.GET("/api/audit/cases", { params: { query: { page, page_size: 50 } } })),
    enabled: allowed && tab === "cases",
  });
  const access = useQuery({
    queryKey: ["audit-access", page],
    queryFn: () => unwrap(api.GET("/api/audit/access", { params: { query: { page, page_size: 50 } } })),
    enabled: allowed && tab === "access",
  });
  if (!allowed) return <Empty>The audit trail is for compliance officers.</Empty>;
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Audit trail</h1>
          <p className="lede">Every case decision, and every time someone opened unmasked personal data. Nothing here can be edited.</p>
        </div>
      </div>
      <div className="tabs" role="group" aria-label="Trail">
        <button type="button" aria-pressed={tab === "cases"} onClick={() => { setTab("cases"); setPage(1); }}>Case decisions</button>
        <button type="button" aria-pressed={tab === "access"} onClick={() => { setTab("access"); setPage(1); }}>Personal-data access</button>
      </div>
      {tab === "cases" ? (
        <QueryView query={cases} label="Loading decisions">
          {(d) => d.total === 0 ? <div className="table-wrap"><Empty>No case decisions yet.</Empty></div> : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>When</th><th>Who</th><th>Did</th><th>Alert</th><th>Status after</th><th>Reason</th></tr></thead>
                <tbody>
                  {d.items.map((e) => (
                    <tr key={e.id}>
                      <td>{stamp(e.at)}</td>
                      <td>{e.actor_name}</td>
                      <td>{ACTION_PAST[e.action] ?? e.action}</td>
                      <td><Link className="mono" to={`/alerts/${e.alert_id}`}>{e.alert_id.slice(0, 8)}</Link></td>
                      <td><StatusPill status={e.to_status} /></td>
                      <td className="muted">{e.note ?? "–"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Pager page={d.page} pageSize={d.page_size} total={d.total} noun="decisions" onPage={setPage} />
            </div>
          )}
        </QueryView>
      ) : (
        <QueryView query={access} label="Loading access log">
          {(d) => d.total === 0 ? <div className="table-wrap"><Empty>No one has opened unmasked personal data yet.</Empty></div> : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>When</th><th>Who</th><th>Opened</th></tr></thead>
                <tbody>
                  {d.items.map((e) => (
                    <tr key={e.id}><td>{stamp(e.at)}</td><td>{e.actor_name}</td><td>{e.resource}, {e.detail}</td></tr>
                  ))}
                </tbody>
              </table>
              <Pager page={d.page} pageSize={d.page_size} total={d.total} noun="views" onPage={setPage} />
            </div>
          )}
        </QueryView>
      )}
    </div>
  );
}
