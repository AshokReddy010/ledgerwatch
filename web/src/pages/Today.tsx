import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, unwrap } from "../api/client";
import { Band, Figure } from "../components/Bits";
import { QueryView } from "../components/States";
import { int, pct, sentence } from "../lib/format";
import { usePersona } from "../lib/session";

export default function Today() {
  const persona = usePersona();
  const q = useQuery({ queryKey: ["overview"], queryFn: () => unwrap(api.GET("/api/overview")) });
  const first = persona.name.split(" ")[0];
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Good to see you, {first}</h1>
          <p className="lede">
            {persona.region ? `Your desk covers ${persona.region}.` : "Your desk covers all eight regions."} Here is
            what needs attention.
          </p>
        </div>
      </div>
      <QueryView query={q} label="Loading your desk">
        {(o) => {
          const status = Object.fromEntries(o.alerts_by_status.map((s) => [s.key, s.count]));
          const ledger = Object.fromEntries(o.ledger_by_status.map((s) => [s.key, s.count]));
          const compliance = persona.role === "compliance";
          return (
            <>
              <section className="figures" aria-label="Your work">
                <Figure label="Open alerts" value={int(status.open)} href="/alerts?status=open"
                  note="Waiting for an analyst" attention={(status.open ?? 0) > 0} />
                <Figure label="Your cases in review" value={int(o.my_open_cases)} href="/alerts?mine=1" />
                {compliance ? (
                  <Figure label="Escalations awaiting your decision" value={int(o.awaiting_my_decision)}
                    href="/alerts?status=escalated" attention={o.awaiting_my_decision > 0}
                    note="Escalated by someone else" />
                ) : (
                  <Figure label="Escalated to compliance" value={int(status.escalated)} href="/alerts?status=escalated" />
                )}
                <Figure label="Accounts needing investigation" value={int(ledger["needs investigation"])}
                  href="/reconciliation" note="Ledger gap above 1 CZK" />
                <Figure label="Standing-order exceptions" value={int(o.standing_order_exceptions)}
                  href="/reconciliation?tab=orders" />
              </section>

              <div className="grid-2">
                <section className="panel" aria-labelledby="by-scenario">
                  <header>
                    <h2 id="by-scenario">Alerts by scenario</h2>
                    <p>{int(o.accounts)} accounts in scope</p>
                  </header>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Scenario</th><th className="num">Alerts</th><th /></tr></thead>
                      <tbody>
                        {o.alerts_by_scenario.map((s) => (
                          <tr key={s.key}>
                            <td>{sentence(s.key)}</td>
                            <td className="num">{int(s.count)}</td>
                            <td className="num"><Link to={`/alerts?scenario=${encodeURIComponent(s.key)}`}>Open queue</Link></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>

                <section className="panel" aria-labelledby="book">
                  <header>
                    <h2 id="book">Loan book by risk band</h2>
                    <p>Defaults to date</p>
                  </header>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Band</th><th className="num">Loans</th><th className="num">Defaulted</th><th className="num">Rate</th></tr></thead>
                      <tbody>
                        {o.loans_by_band.map((b) => (
                          <tr key={b.key} className="link-row">
                            <td><Link to={`/credit?band=${b.key}`}><Band band={b.key} /></Link></td>
                            <td className="num">{int(b.count)}</td>
                            <td className="num">{int(b.value)}</td>
                            <td className="num">{pct((b.value ?? 0) / b.count)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              </div>

              <p className="muted" style={{ fontSize: "var(--step--1)" }}>
                Data built {o.build.built_at.slice(0, 10)} from revision <span className="mono">{o.build.revision}</span>
                {o.build.tests_passed + o.build.tests_failed > 0 &&
                  `: ${int(o.build.tests_passed)} data tests passed, ${int(o.build.tests_failed)} failed`}
                .
              </p>
            </>
          );
        }}
      </QueryView>
    </div>
  );
}
