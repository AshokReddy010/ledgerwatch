import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api, unwrap } from "../api/client";
import { Band } from "../components/Bits";
import { Contributions } from "../components/Contributions";
import { QueryView } from "../components/States";
import { czk, date, pct, sentence } from "../lib/format";

export default function LoanDetail() {
  const { loanId = "" } = useParams();
  const id = Number(loanId);
  const q = useQuery({
    queryKey: ["loan", id],
    queryFn: () => unwrap(api.GET("/api/credit/loans/{loan_id}", { params: { path: { loan_id: id } } })),
  });
  return (
    <div className="page">
      <QueryView query={q} label="Loading the loan">
        {(l) => (
          <>
            <div className="page-head">
              <div>
                <div className="crumbs"><Link to="/credit">Loan book</Link> / loan <span className="mono">{l.loan_id}</span></div>
                <h1>Loan {l.loan_id}: {czk(l.amount_czk)} over {l.duration_months} months</h1>
                <p className="lede">
                  Granted {date(l.granted_on)} on account <Link className="mono" to={`/accounts/${l.account_id}`}>{l.account_id}</Link>, {l.region}.
                </p>
              </div>
              {l.defaulted ? <span className="pill bad">Defaulted</span> : <span className="pill good">Performing</span>}
            </div>

            <section className="figures" aria-label="Score">
              <div className="figure"><span className="label">Risk band</span><span className="value"><Band band={l.score.band} /></span></div>
              <div className="figure"><span className="label">Score</span><span className="value">{l.score.points}</span><span className="note">600 = odds of 30 to 1</span></div>
              <div className="figure"><span className="label">Probability of default</span><span className="value">{pct(l.score.pd)}</span>
                <span className="note">{pct(l.out_of_fold_pd)} from a model that never saw this loan</span></div>
              <div className="figure"><span className="label">Repayments</span><span className="value">{l.installments_paid} of {l.installments_due}</span>
                <span className="note">{sentence(l.repayment_position)}</span></div>
            </section>

            <div className="grid-2" style={{ gridTemplateColumns: "minmax(0, 2fr) minmax(0, 1fr)" }}>
              <section className="panel" aria-labelledby="why-h">
                <header>
                  <h2 id="why-h">Why it scored this way</h2>
                  <p>Points against a typical applicant, input by input</p>
                </header>
                <Contributions score={l.score} />
              </section>
              <section className="panel" aria-labelledby="reasons-h">
                <header><h2 id="reasons-h">Main reasons</h2></header>
                {l.score.reasons.length ? (
                  <>
                    <p className="muted" style={{ fontSize: "var(--step--1)" }}>
                      What raised the risk most. These are the reasons a lender gives an applicant it declines.
                    </p>
                    <ol style={{ margin: "10px 0 0", paddingLeft: 20 }}>
                      {l.score.reasons.map((r) => <li key={r}>{r}</li>)}
                    </ol>
                  </>
                ) : (
                  <p>Nothing about this account raised the risk above a typical applicant.</p>
                )}
                <dl className="facts" style={{ marginTop: 16 }}>
                  <dt>Owner age</dt><dd>{l.owner_age ?? <span className="muted">Hidden</span>}</dd>
                  <dt>Owner gender</dt><dd>{l.owner_gender ?? <span className="muted">Hidden</span>}</dd>
                </dl>
                <p className="muted" style={{ fontSize: "var(--step--1)", marginTop: 8 }}>
                  Neither is a model input; compliance sees them for fairness reviews.
                </p>
              </section>
            </div>
          </>
        )}
      </QueryView>
    </div>
  );
}
