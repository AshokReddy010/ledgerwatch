import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, unwrap } from "../api/client";
import { Band, Pager } from "../components/Bits";
import { LedgerStrip, TurnoverChart } from "../components/Charts";
import { Empty, QueryView } from "../components/States";
import { czk, czk2, date, int, pct, sentence } from "../lib/format";

const LEDGER_NOTE: Record<string, string> = {
  reconciled: "The bank's recorded balance matches the balance rebuilt from postings on every day.",
  "rounding only": "Differences stay within 1 CZK: interest postings were rounded to 0.1 CZK.",
  "needs investigation": "On some day the recorded balance differs from the postings by more than 1 CZK.",
};

export default function Account() {
  const { accountId = "" } = useParams();
  const id = Number(accountId);
  const [page, setPage] = useState(1);
  const [onlyDrift, setOnlyDrift] = useState(false);
  const account = useQuery({
    queryKey: ["account", id],
    queryFn: () => unwrap(api.GET("/api/accounts/{account_id}", { params: { path: { account_id: id } } })),
    enabled: Number.isInteger(id),
  });
  const txs = useQuery({
    queryKey: ["account-tx", id, page],
    queryFn: () =>
      unwrap(api.GET("/api/accounts/{account_id}/transactions", { params: { path: { account_id: id }, query: { page, page_size: 25 } } })),
    enabled: account.isSuccess,
    placeholderData: (prev) => prev,
  });
  const ledger = useQuery({
    queryKey: ["account-ledger", id],
    queryFn: () => unwrap(api.GET("/api/accounts/{account_id}/ledger", { params: { path: { account_id: id } } })),
    enabled: account.isSuccess,
  });

  if (!Number.isInteger(id)) return <Empty>That is not an account number.</Empty>;

  return (
    <div className="page">
      <QueryView query={account} label="Loading the account">
        {(a) => (
          <>
            <div className="page-head">
              <div>
                <div className="crumbs">Account</div>
                <h1>Account <span className="mono">{a.account_id}</span></h1>
                <p className="lede">
                  {a.district_name}, {a.region}. Opened {date(a.opened_on)}; statements {a.statement_frequency}.
                </p>
              </div>
            </div>

            <div className="grid-3">
              <section className="panel" aria-labelledby="holder-h">
                <header><h2 id="holder-h">Holder</h2>{a.holder.birth_date_masked && <p>Masked for your role</p>}</header>
                <dl className="facts">
                  <dt>Client</dt><dd className="mono">{a.holder.client_id}</dd>
                  <dt>Born</dt><dd>{a.holder.birth_date_masked ? (a.holder.birth_date ?? "–").slice(0, 4) : date(a.holder.birth_date)}</dd>
                  <dt>Gender</dt><dd>{a.holder.gender ?? <span className="muted">Hidden</span>}</dd>
                  <dt>Second user</dt><dd>{a.has_disponent ? "Yes" : "No"}</dd>
                  <dt>Cards</dt><dd>{a.cards ? `${a.cards} (${a.best_card})` : "None"}</dd>
                </dl>
              </section>
              <section className="panel" aria-labelledby="ledger-h">
                <header><h2 id="ledger-h">Ledger</h2><span className={`pill ${a.ledger.status === "needs investigation" ? "bad" : "good"}`}>{sentence(a.ledger.status)}</span></header>
                <p className="muted" style={{ fontSize: "var(--step--1)" }}>{LEDGER_NOTE[a.ledger.status]}</p>
                <dl className="facts" style={{ marginTop: 12 }}>
                  <dt>Final balance</dt><dd>{czk2(a.ledger.final_balance_czk)}</dd>
                  <dt>Largest gap</dt><dd>{czk2(a.ledger.max_abs_drift_czk)}</dd>
                  <dt>Days matched</dt><dd>{int(a.ledger.matched_days)} of {int(a.ledger.posting_days)}</dd>
                </dl>
              </section>
              <section className="panel" aria-labelledby="loan-h">
                <header><h2 id="loan-h">Loan</h2>{a.loan && <Band band={a.loan.risk_band ?? "–"} />}</header>
                {a.loan ? (
                  <dl className="facts">
                    <dt>Granted</dt><dd>{date(a.loan.granted_on)}</dd>
                    <dt>Amount</dt><dd>{czk(a.loan.amount_czk)} over {a.loan.duration_months} months</dd>
                    <dt>Status</dt><dd>{sentence(a.loan.status)}</dd>
                    <dt>Repayments</dt><dd>{a.loan.installments_paid} of {a.loan.installments_due} due{a.loan.shortfall_czk > 0 ? `, ${czk(a.loan.shortfall_czk)} short` : ""}</dd>
                    <dt>Probability of default</dt><dd>{pct(a.loan.pd)} · <Link to={`/credit/loans/${a.loan.loan_id}`}>Why</Link></dd>
                  </dl>
                ) : (
                  <p className="muted">No loan on this account.</p>
                )}
              </section>
            </div>

            <section className="panel" aria-labelledby="turnover-h">
              <header><h2 id="turnover-h">Money in and out, by month</h2><p>{a.months.length} months</p></header>
              <TurnoverChart months={a.months} title={`Monthly turnover of account ${a.account_id}`} />
            </section>

            <section className="panel" aria-labelledby="strip-h">
              <header>
                <h2 id="strip-h">Ledger reconciliation, day by day</h2>
                <p>Each day's postings summed onto the opening balance, against the balance the bank recorded</p>
              </header>
              <QueryView query={ledger} label="Loading the ledger">
                {(days) => (
                  <>
                    <LedgerStrip days={days} title={`Rebuilt balance and recorded-balance gap for account ${a.account_id}`} />
                    <label className="check" style={{ margin: "12px 0" }}>
                      <input type="checkbox" checked={onlyDrift} onChange={(e) => setOnlyDrift(e.target.checked)} />
                      List the days the gap changed ({days.filter((d) => d.drift_change_czk !== 0).length})
                    </label>
                    {onlyDrift && (
                      <div className="table-wrap" style={{ maxHeight: 360 }}>
                        <table>
                          <thead><tr><th>Date</th><th className="num">Rebuilt</th><th className="num">Recorded</th><th className="num">Gap</th><th className="num">Change</th><th>Cause</th></tr></thead>
                          <tbody>
                            {days.filter((d) => d.drift_change_czk !== 0).map((d) => (
                              <tr key={d.posted_on}>
                                <td>{date(d.posted_on)}</td>
                                <td className="num">{czk2(d.expected_closing_czk)}</td>
                                <td className="num">{czk2(d.recorded_closing_czk)}</td>
                                <td className={`num ${Math.abs(d.drift_czk) > 1 ? "risk" : ""}`}>{d.drift_czk.toFixed(2)}</td>
                                <td className="num">{d.drift_change_czk.toFixed(2)}</td>
                                <td>{d.drift_cause}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </>
                )}
              </QueryView>
            </section>

            <section aria-labelledby="tx-h" style={{ display: "grid", gap: 12 }}>
              <h2 id="tx-h">Postings</h2>
              <QueryView query={txs} label="Loading postings">
                {(t) => (
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Date</th><th>Channel</th><th>Purpose</th><th>Counterparty</th><th className="num">Amount</th><th className="num">Balance after</th></tr></thead>
                      <tbody>
                        {t.items.map((p) => (
                          <tr key={p.transaction_id}>
                            <td>{date(p.posted_on)}</td>
                            <td>{p.channel ?? "–"}</td>
                            <td className="muted">{p.purpose ?? "–"}</td>
                            <td className="mono">{p.partner_bank ? `${p.partner_bank} ${p.partner_account ?? ""}` : "–"}</td>
                            <td className={`num ${p.direction === "credit" ? "ok" : ""}`}>{p.direction === "debit" ? "−" : "+"}{czk2(p.amount_czk)}</td>
                            <td className="num">{czk2(p.balance_after_czk)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <Pager page={t.page} pageSize={t.page_size} total={t.total} noun="postings" onPage={setPage} />
                  </div>
                )}
              </QueryView>
            </section>

            {a.standing_orders.length > 0 && (
              <section aria-labelledby="so-h" style={{ display: "grid", gap: 12 }}>
                <h2 id="so-h">Standing orders</h2>
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>Order</th><th>Purpose</th><th className="num">Amount</th><th className="num">Months paid</th><th className="num">Missed</th><th>Status</th></tr></thead>
                    <tbody>
                      {a.standing_orders.map((o) => (
                        <tr key={o.order_id}>
                          <td className="mono">{o.order_id}</td>
                          <td>{o.purpose ?? "–"}</td>
                          <td className="num">{czk(o.amount_czk)}</td>
                          <td className="num">{o.months_paid} of {o.months_due}</td>
                          <td className={`num ${o.months_missed ? "risk" : ""}`}>{o.months_missed}</td>
                          <td>{sentence(o.status)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}

            {a.alerts.length > 0 && (
              <section aria-labelledby="al-h" style={{ display: "grid", gap: 12 }}>
                <h2 id="al-h">Alerts</h2>
                <ul style={{ margin: 0, paddingLeft: 18 }}>
                  {a.alerts.map((x) => (
                    <li key={x.alert_id}><Link to={`/alerts/${x.alert_id}`}>{sentence(x.scenario)}, {date(x.alert_on)}</Link> <span className="muted">· {czk(x.amount_czk)}</span></li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </QueryView>
    </div>
  );
}
