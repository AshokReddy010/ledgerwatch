import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, unwrap } from "../api/client";
import { Figure, Pager } from "../components/Bits";
import { DriftByMonth } from "../components/Charts";
import { QueryView } from "../components/States";
import { czk, czk2, date, int, sentence, signed } from "../lib/format";

type OrderStatus = "missed months" | "stopped while on file" | "never executed";
type LedgerFilter = "needs investigation" | "rounding only" | "reconciled" | "all";

export default function Reconciliation() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "orders" ? "orders" : "ledger";
  const page = Number(params.get("page") ?? 1);
  const ledgerStatus = (params.get("status") ?? "needs investigation") as LedgerFilter;
  const orderStatus = (params.get("order") ?? "") as OrderStatus | "";
  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    if (!("page" in patch)) next.delete("page");
    setParams(next);
  };

  const summary = useQuery({ queryKey: ["rec-summary"], queryFn: () => unwrap(api.GET("/api/reconciliation/summary")) });
  const accounts = useQuery({
    queryKey: ["rec-accounts", ledgerStatus, page],
    queryFn: () => unwrap(api.GET("/api/reconciliation/accounts", { params: { query: { status: ledgerStatus, page, page_size: 25 } } })),
    enabled: tab === "ledger",
    placeholderData: (prev) => prev,
  });
  const orders = useQuery({
    queryKey: ["rec-orders", orderStatus, page],
    queryFn: () =>
      unwrap(api.GET("/api/reconciliation/standing-orders", { params: { query: { status: orderStatus || undefined, page, page_size: 25 } } })),
    enabled: tab === "orders",
    placeholderData: (prev) => prev,
  });

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Reconciliation</h1>
          <p className="lede">
            Every account's balance is rebuilt from its postings each day and compared with the balance the bank recorded.
          </p>
        </div>
      </div>

      <QueryView query={summary} label="Loading the summary">
        {(s) => {
          const accountsBy = Object.fromEntries(s.accounts_by_status.map((c) => [c.key, c.count]));
          const days = s.days_by_status.reduce((n, c) => n + c.count, 0);
          const matched = s.days_by_status.find((c) => c.key === "matched")?.count ?? 0;
          const interest = s.drift_by_cause.find((c) => c.key === "interest posting rounded");
          const other = s.drift_by_cause.filter((c) => c.key !== "interest posting rounded");
          return (
            <>
              <section className="figures" aria-label="Ledger status">
                <Figure label="Accounts reconciled to the crown" value={int(accountsBy.reconciled)} />
                <Figure label="Rounding differences only" value={int(accountsBy["rounding only"])} note="Never more than 1 CZK" />
                <Figure label="Needs investigation" value={int(accountsBy["needs investigation"])} attention
                  note="Gap above 1 CZK on some day" />
                <Figure label="Account-days matched exactly" value={int(matched)} note={`of ${int(days)}`} />
              </section>
              <div className="grid-2" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.6fr)" }}>
                <section className="panel" aria-labelledby="cause-h">
                  <header><h2 id="cause-h">What moved the gap</h2><p>Days on which the gap changed</p></header>
                  <p>
                    <strong>{int(interest?.count)}</strong> of the changes fell on interest days, together{" "}
                    <strong>{signed(interest?.value ?? 0)} CZK</strong>: the bank rounded each interest posting to
                    0.1 CZK but kept the balance unrounded.
                  </p>
                  <div className="table-wrap" style={{ marginTop: 14 }}>
                    <table>
                      <thead><tr><th>Cause</th><th className="num">Days</th><th className="num">Net CZK</th></tr></thead>
                      <tbody>
                        {[interest, ...other].filter(Boolean).map((c) => (
                          <tr key={c!.key}><td>{sentence(c!.key)}</td><td className="num">{int(c!.count)}</td><td className="num">{signed(c!.value ?? 0)}</td></tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
                <section className="panel" aria-labelledby="month-h">
                  <header><h2 id="month-h">Net gap movement by month</h2></header>
                  <DriftByMonth rows={s.drift_by_month} title="Net change in the ledger gap by month and cause" />
                </section>
              </div>
            </>
          );
        }}
      </QueryView>

      <div className="tabs" role="group" aria-label="Exceptions">
        <button type="button" aria-pressed={tab === "ledger"} onClick={() => set({ tab: "" })}>Ledger exceptions</button>
        <button type="button" aria-pressed={tab === "orders"} onClick={() => set({ tab: "orders" })}>Standing orders</button>
      </div>

      {tab === "ledger" ? (
        <>
          <div className="filters">
            <label>
              Accounts
              <select value={ledgerStatus} onChange={(e) => set({ status: e.target.value })}>
                <option value="needs investigation">Needs investigation</option>
                <option value="rounding only">Rounding only</option>
                <option value="reconciled">Reconciled</option>
                <option value="all">All</option>
              </select>
            </label>
          </div>
          <QueryView query={accounts} label="Loading accounts">
            {(d) => (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Account</th><th>District</th><th className="num">Largest gap</th><th className="num">Gap at the end</th><th className="num">Days over 1 CZK</th><th className="num">Changes on interest days</th><th>First gap</th></tr></thead>
                  <tbody>
                    {d.items.map((r) => (
                      <tr key={r.account_id} className="link-row" onClick={() => navigate(`/accounts/${r.account_id}`)}>
                        <td><Link to={`/accounts/${r.account_id}`} className="mono" onClick={(e) => e.stopPropagation()}>{r.account_id}</Link></td>
                        <td>{r.district_name}, {r.region}</td>
                        <td className={`num ${r.max_abs_drift_czk > 1 ? "risk" : ""}`}>{czk2(r.max_abs_drift_czk)}</td>
                        <td className="num">{czk2(r.final_drift_czk)}</td>
                        <td className="num">{int(r.break_days)}</td>
                        <td className="num">{int(r.drift_events_on_interest_days)} of {int(r.drift_events)}</td>
                        <td>{date(r.first_drift_on)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <Pager page={d.page} pageSize={d.page_size} total={d.total} noun="accounts" onPage={(p) => set({ page: String(p) })} />
              </div>
            )}
          </QueryView>
        </>
      ) : (
        <>
          <div className="filters">
            <label>
              Exception
              <select value={orderStatus} onChange={(e) => set({ order: e.target.value })}>
                <option value="">All exceptions</option>
                <option value="missed months">Missed months</option>
                <option value="stopped while on file">Stopped while on file</option>
                <option value="never executed">Never executed</option>
              </select>
            </label>
          </div>
          <QueryView query={orders} label="Loading standing orders">
            {(d) => (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Order</th><th>Account</th><th>Purpose</th><th>Payee bank</th><th className="num">Amount</th><th className="num">Paid</th><th className="num">Missed</th><th>Exception</th></tr></thead>
                  <tbody>
                    {d.items.map((o) => (
                      <tr key={o.order_id}>
                        <td className="mono">{o.order_id}</td>
                        <td><Link className="mono" to={`/accounts/${o.account_id}`}>{o.account_id}</Link></td>
                        <td>{o.purpose ?? "–"}</td>
                        <td>{o.payee_bank ?? "–"}</td>
                        <td className="num">{czk(o.amount_czk)}</td>
                        <td className="num">{o.months_paid} of {o.months_due}</td>
                        <td className={`num ${o.months_missed ? "risk" : ""}`}>{o.months_missed}</td>
                        <td>{sentence(o.status)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <Pager page={d.page} pageSize={d.page_size} total={d.total} noun="orders" onPage={(p) => set({ page: String(p) })} />
              </div>
            )}
          </QueryView>
        </>
      )}
    </div>
  );
}
