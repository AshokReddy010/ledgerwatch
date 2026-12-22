import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, unwrap, type S } from "../api/client";
import { Band } from "../components/Bits";
import { Contributions } from "../components/Contributions";
import { ErrorNotice, QueryView } from "../components/States";
import { pct } from "../lib/format";

type Values = Record<string, string>;
const STEP: Record<string, string> = { share: "0.01", "yes/no": "1", "%": "0.1" };

export default function ScoreApplication() {
  const card = useQuery({ queryKey: ["credit-model"], queryFn: () => unwrap(api.GET("/api/credit/model")) });
  const [values, setValues] = useState<Values>({});
  const score = useMutation({
    mutationFn: (body: S["Application"]) => unwrap(api.POST("/api/credit/score", { body })),
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    const body: Record<string, number | boolean> = {};
    for (const [k, v] of Object.entries(values)) {
      if (v.trim() === "") continue;
      body[k] = k === "had_card" ? v === "1" : Number(v);
    }
    score.mutate(body as S["Application"]);
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Score an application</h1>
          <p className="lede">
            Enter what you know. Anything left blank takes the typical applicant's value, so you can see how one input
            moves the score.
          </p>
        </div>
      </div>
      <QueryView query={card} label="Loading the model">
        {(m) => (
          <div className="split" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.2fr)" }}>
            <form className="panel" onSubmit={submit} aria-labelledby="inputs-h">
              <header>
                <h2 id="inputs-h">Application</h2>
                <p>Trained on {m.trained_on_loans} loans, {m.trained_on_defaults} defaults</p>
              </header>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))", gap: 12 }}>
                {m.features.map((f) =>
                  f.unit === "yes/no" ? (
                    <label key={f.feature}>
                      {f.label}
                      <select value={values[f.feature] ?? ""} onChange={(e) => setValues({ ...values, [f.feature]: e.target.value })}>
                        <option value="">Typical</option>
                        <option value="1">Yes</option>
                        <option value="0">No</option>
                      </select>
                    </label>
                  ) : (
                    <label key={f.feature}>
                      {f.label}{f.unit !== "count" && f.unit !== "share" ? ` (${f.unit})` : f.unit === "share" ? " (0 to 1)" : ""}
                      <input type="number" inputMode="decimal" step={STEP[f.unit] ?? "1"}
                        placeholder={`Typical ${Math.round(f.median * 100) / 100}`}
                        value={values[f.feature] ?? ""} onChange={(e) => setValues({ ...values, [f.feature]: e.target.value })} />
                    </label>
                  ),
                )}
              </div>
              <div style={{ display: "flex", gap: 8, marginTop: 16 }}>
                <button type="submit" className="primary" disabled={score.isPending}>Score</button>
                <button type="button" onClick={() => { setValues({}); score.reset(); }}>Clear</button>
              </div>
              {score.error && <div style={{ marginTop: 12 }}><ErrorNotice error={score.error} /></div>}
            </form>

            <section className="panel" aria-labelledby="result-h" aria-live="polite">
              <header><h2 id="result-h">Result</h2></header>
              {score.data ? (
                <div style={{ display: "grid", gap: 16 }}>
                  <div className="figures">
                    <div className="figure"><span className="label">Band</span><span className="value"><Band band={score.data.band} /></span></div>
                    <div className="figure"><span className="label">Score</span><span className="value">{score.data.points}</span></div>
                    <div className="figure"><span className="label">Probability of default</span><span className="value">{pct(score.data.pd)}</span></div>
                  </div>
                  {score.data.reasons.length > 0 && (
                    <p><strong>Main reasons:</strong> {score.data.reasons.join("; ")}.</p>
                  )}
                  <Contributions score={score.data} />
                </div>
              ) : (
                <p className="muted">
                  Bands: {Object.entries(m.bands).map(([b, r]) => `${b} ${r}`).join(", ")}. {m.base_points} points means
                  odds of {m.base_odds} good loans to 1 bad; every {m.points_to_double} points doubles the odds.
                </p>
              )}
            </section>
          </div>
        )}
      </QueryView>
    </div>
  );
}
