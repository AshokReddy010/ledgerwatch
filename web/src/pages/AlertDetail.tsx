import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api, unwrap } from "../api/client";
import { StatusPill } from "../components/Bits";
import { CasePanel } from "../components/CasePanel";
import { TurnoverChart } from "../components/Charts";
import { QueryView } from "../components/States";
import { czk, date, reason, sentence } from "../lib/format";

export default function AlertDetail() {
  const { alertId = "" } = useParams();
  const q = useQuery({
    queryKey: ["alert", alertId],
    queryFn: () => unwrap(api.GET("/api/alerts/{alert_id}", { params: { path: { alert_id: alertId } } })),
  });
  return (
    <div className="page">
      <QueryView query={q} label="Loading the alert">
        {(a) => {
          const spike = a.scenario === "turnover spike";
          // What made the rule fire: the qualifying cash deposits for structuring, the alert day otherwise.
          const flagged = (p: { posted_on: string; amount_czk: number; direction: string; channel?: string | null }) =>
            spike
              ? false
              : a.scenario === "structuring"
                ? p.channel === "cash deposit" && p.amount_czk >= 40000 && p.amount_czk < 50000
                : p.posted_on === a.alert_on;
          return (
            <>
              <div className="page-head">
                <div>
                  <div className="crumbs"><Link to="/alerts">Alert queue</Link> / <span className="mono">{a.alert_id.slice(0, 8)}</span></div>
                  <h1>{sentence(a.scenario)} on account <Link to={`/accounts/${a.account_id}`} className="mono">{a.account_id}</Link></h1>
                  <p className="lede">{reason(a.reason)}.</p>
                  <p className="muted">{a.region} · {date(a.alert_on)}</p>
                </div>
              </div>

              <div className="split">
                <div className="page" style={{ gap: 20 }}>
                  <section className="panel">
                    <header><h2>Why this scenario matters</h2></header>
                    <p>{a.scenario_note}</p>
                    <dl className="facts" style={{ marginTop: 14 }}>
                      <dt>Amount</dt><dd>{czk(a.amount_czk)}</dd>
                      <dt>Alerts on this account</dt><dd>{a.alerts_on_account}</dd>
                    </dl>
                  </section>

                  <section className="panel" aria-labelledby="months-h">
                    <header>
                      <h2 id="months-h">Money in and out, by month</h2>
                      <p>The year before the alert and four months after</p>
                    </header>
                    <TurnoverChart months={a.months} mark={a.alert_on} title={`Monthly turnover of account ${a.account_id}`} />
                  </section>

                  <section className="panel" aria-labelledby="postings-h">
                    <header>
                      <h2 id="postings-h">Postings around the alert</h2>
                      <p>{date(a.window_from)} to {date(a.window_to)}{spike ? "" : "; the postings that triggered it are highlighted"}</p>
                    </header>
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr><th>Date</th><th>Channel</th><th>Purpose</th><th>Counterparty</th><th className="num">Amount</th><th className="num">Balance after</th></tr>
                        </thead>
                        <tbody>
                          {a.postings.map((p) => (
                            <tr key={p.transaction_id} className={flagged(p) ? "highlight" : undefined}>
                              <td>{date(p.posted_on)}</td>
                              <td>{p.channel ?? "–"}</td>
                              <td className="muted">{p.purpose ?? "–"}</td>
                              <td className="mono">{p.partner_bank ? `${p.partner_bank} ${p.partner_account ?? ""}` : "–"}</td>
                              <td className={`num ${p.direction === "debit" ? "" : "ok"}`}>
                                {p.direction === "debit" ? "−" : "+"}{czk(p.amount_czk)}
                              </td>
                              <td className="num">{czk(p.balance_after_czk)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </section>

                  {a.other_alerts.length > 0 && (
                    <section className="panel" aria-labelledby="other-h">
                      <header><h2 id="other-h">Other alerts on this account</h2></header>
                      <div className="table-wrap">
                        <table>
                          <thead><tr><th>Date</th><th>Scenario</th><th className="num">Amount</th><th>Status</th></tr></thead>
                          <tbody>
                            {a.other_alerts.map((o) => (
                              <tr key={o.alert_id}>
                                <td>{date(o.alert_on)}</td>
                                <td><Link to={`/alerts/${o.alert_id}`}>{sentence(o.scenario)}</Link></td>
                                <td className="num">{czk(o.amount_czk)}</td>
                                <td><StatusPill status={o.status} /></td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </section>
                  )}
                </div>
                <div className="sticky">
                  <CasePanel alertId={alertId} detail={a} />
                </div>
              </div>
            </>
          );
        }}
      </QueryView>
    </div>
  );
}
