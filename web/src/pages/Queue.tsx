import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, unwrap } from "../api/client";
import { Pager, StatusPill } from "../components/Bits";
import { Empty, QueryView } from "../components/States";
import { czk, date, reason, sentence } from "../lib/format";
import { usePersona } from "../lib/session";

const STATUSES = [
  ["open", "Open"],
  ["in_review", "In review"],
  ["escalated", "Escalated"],
  ["closed", "Closed"],
  ["reported", "Reported"],
  ["all", "All"],
] as const;
const SCENARIOS = ["structuring", "pass-through", "turnover spike", "dormant reactivation"];
const REGIONS = ["Prague", "central Bohemia", "east Bohemia", "north Bohemia", "north Moravia", "south Bohemia", "south Moravia", "west Bohemia"];
type Status = "open" | "in_review" | "escalated" | "closed" | "reported";
type Sort = "newest" | "oldest" | "amount";

export default function Queue() {
  const persona = usePersona();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? (params.get("mine") ? "all" : "open");
  const scenario = params.get("scenario") ?? "";
  const region = params.get("region") ?? "";
  const mine = params.get("mine") === "1";
  const sort = (params.get("sort") ?? "newest") as Sort;
  const page = Number(params.get("page") ?? 1);

  const set = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(patch)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    if (!("page" in patch)) next.delete("page");
    setParams(next);
  };

  const q = useQuery({
    queryKey: ["alerts", status, scenario, region, mine, sort, page],
    queryFn: () =>
      unwrap(
        api.GET("/api/alerts", {
          params: {
            query: {
              status: status !== "all" ? [status as Status] : undefined,
              scenario: scenario ? [scenario] : undefined,
              region: region || undefined,
              mine,
              sort,
              page,
              page_size: 50,
            },
          },
        }),
      ),
    placeholderData: (prev) => prev,
  });

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Alert queue</h1>
          <p className="lede">Claim an alert to review it. Close it with a reason, or escalate it to compliance.</p>
        </div>
      </div>

      <div className="tabs" role="group" aria-label="Case status">
        {STATUSES.map(([key, label]) => (
          <button key={key} type="button" aria-pressed={status === key} onClick={() => set({ status: key, mine: null })}>
            {label}
          </button>
        ))}
      </div>

      <div className="filters">
        <label>
          Scenario
          <select value={scenario} onChange={(e) => set({ scenario: e.target.value })}>
            <option value="">All scenarios</option>
            {SCENARIOS.map((s) => <option key={s} value={s}>{sentence(s)}</option>)}
          </select>
        </label>
        {!persona.region && (
          <label>
            Region
            <select value={region} onChange={(e) => set({ region: e.target.value })}>
              <option value="">All regions</option>
              {REGIONS.map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
          </label>
        )}
        <label>
          Sort
          <select value={sort} onChange={(e) => set({ sort: e.target.value })}>
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
            <option value="amount">Largest amount</option>
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={mine} onChange={(e) => set({ mine: e.target.checked ? "1" : null, status: e.target.checked ? "all" : "open" })} />
          Only my cases
        </label>
      </div>

      <QueryView query={q} label="Loading alerts">
        {(data) =>
          data.total === 0 ? (
            <div className="table-wrap"><Empty>No alerts match these filters.</Empty></div>
          ) : (
            <div className="table-wrap">
              <table>
                <caption className="visually-hidden">Alerts</caption>
                <thead>
                  <tr>
                    <th>Date</th><th>Scenario</th><th>Account</th><th>Region</th>
                    <th className="num">Amount</th><th>Why it fired</th><th>Status</th><th>Owner</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((a) => (
                    <tr key={a.alert_id} className="link-row" onClick={() => navigate(`/alerts/${a.alert_id}`)}>
                      <td>{date(a.alert_on)}</td>
                      <td><Link to={`/alerts/${a.alert_id}`} onClick={(e) => e.stopPropagation()}>{sentence(a.scenario)}</Link></td>
                      <td className="mono">{a.account_id}</td>
                      <td>{a.region}</td>
                      <td className="num">{czk(a.amount_czk)}</td>
                      <td className="muted">{reason(a.reason)}</td>
                      <td><StatusPill status={a.status} /></td>
                      <td>{a.owner_name ?? <span className="muted">–</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} noun="alerts"
                onPage={(p) => set({ page: String(p) })} />
            </div>
          )
        }
      </QueryView>
    </div>
  );
}
