import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, unwrap } from "../api/client";
import { Band, Pager } from "../components/Bits";
import { QueryView } from "../components/States";
import { czk, date, pct } from "../lib/format";

type BandKey = "A" | "B" | "C" | "D";
type Outcome = "defaulted" | "performing";
type Sort = "riskiest" | "safest" | "newest" | "largest";

export default function LoanBook() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const band = (params.get("band") ?? "") as BandKey | "";
  const outcome = (params.get("outcome") ?? "") as Outcome | "";
  const sort = (params.get("sort") ?? "riskiest") as Sort;
  const page = Number(params.get("page") ?? 1);
  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    if (!("page" in patch)) next.delete("page");
    setParams(next);
  };
  const q = useQuery({
    queryKey: ["loans", band, outcome, sort, page],
    queryFn: () =>
      unwrap(api.GET("/api/credit/loans", { params: { query: { band: band || undefined, outcome: outcome || undefined, sort, page, page_size: 50 } } })),
    placeholderData: (prev) => prev,
  });
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Loan book</h1>
          <p className="lede">
            Each loan scored on the six months of account behaviour before it was granted. Gender and age are not
            inputs.
          </p>
        </div>
        <Link className="button" to="/credit/score">Score an application</Link>
      </div>
      <div className="filters">
        <label>
          Band
          <select value={band} onChange={(e) => set({ band: e.target.value })}>
            <option value="">All bands</option>
            <option value="A">A: above 640 points</option>
            <option value="B">B: 601 to 640</option>
            <option value="C">C: 561 to 600</option>
            <option value="D">D: 560 and below</option>
          </select>
        </label>
        <label>
          Outcome
          <select value={outcome} onChange={(e) => set({ outcome: e.target.value })}>
            <option value="">Any outcome</option>
            <option value="defaulted">Defaulted</option>
            <option value="performing">Performing</option>
          </select>
        </label>
        <label>
          Sort
          <select value={sort} onChange={(e) => set({ sort: e.target.value })}>
            <option value="riskiest">Riskiest first</option>
            <option value="safest">Safest first</option>
            <option value="newest">Newest first</option>
            <option value="largest">Largest first</option>
          </select>
        </label>
      </div>
      <QueryView query={q} label="Loading loans">
        {(d) => (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Loan</th><th>Account</th><th>Granted</th><th className="num">Amount</th><th className="num">Term</th><th>Band</th><th className="num">Points</th><th className="num">Probability of default</th><th>Outcome</th></tr>
              </thead>
              <tbody>
                {d.items.map((l) => (
                  <tr key={l.loan_id} className="link-row" onClick={() => navigate(`/credit/loans/${l.loan_id}`)}>
                    <td><Link className="mono" to={`/credit/loans/${l.loan_id}`} onClick={(e) => e.stopPropagation()}>{l.loan_id}</Link></td>
                    <td className="mono">{l.account_id}</td>
                    <td>{date(l.granted_on)}</td>
                    <td className="num">{czk(l.amount_czk)}</td>
                    <td className="num">{l.duration_months} mo</td>
                    <td><Band band={l.risk_band} /></td>
                    <td className="num">{l.score_points}</td>
                    <td className="num">{pct(l.pd)}</td>
                    <td>{l.defaulted ? <span className="pill bad">Defaulted</span> : <span className="pill good">Performing</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <Pager page={d.page} pageSize={d.page_size} total={d.total} noun="loans" onPage={(p) => set({ page: String(p) })} />
          </div>
        )}
      </QueryView>
    </div>
  );
}
