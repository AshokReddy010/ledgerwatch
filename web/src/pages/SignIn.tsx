import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { initials } from "../components/Layout";
import { resetForPersona } from "../lib/session";
import { ErrorNotice, Loading } from "../components/States";

const CAN = {
  analyst: "Works alerts in every region. Personal data masked.",
  regional_analyst: "Works alerts in south Moravia only. Personal data masked.",
  compliance: "Sees personal data in full, decides escalations, reads the audit trail.",
} as const;

export default function SignIn() {
  const qc = useQueryClient();
  const personas = useQuery({ queryKey: ["personas"], queryFn: () => unwrap(api.GET("/api/personas")) });
  const signIn = useMutation({
    mutationFn: (persona_id: string) => unwrap(api.POST("/api/session", { body: { persona_id } })),
    onSuccess: (s) => resetForPersona(qc, s.persona ?? null),
  });

  return (
    <div className="signin">
      <section className="signin-intro">
        <div style={{ display: "grid", gap: 16 }}>
          <h1>Monitoring, reconciliation and credit for one bank's ledger</h1>
          <p>
            A Czech retail bank's postings from 1993 to 1998, rebuilt and checked day by day. Alerts from four
            monitoring scenarios arrive as cases; every decision is recorded.
          </p>
        </div>
        <div className="stats">
          <div><b>1,056,320</b><span>postings</span></div>
          <div><b>4,500</b><span>accounts</span></div>
          <div><b>319</b><span>alerts</span></div>
        </div>
      </section>
      <section className="signin-pick" aria-labelledby="pick">
        <div>
          <h2 id="pick">Sign in as</h2>
          <p className="muted" style={{ marginTop: 6 }}>
            This demo has no passwords. Each person has a different role, and the server decides what each one may
            see and do.
          </p>
        </div>
        {personas.isPending && <Loading label="Loading people" />}
        {personas.error && <ErrorNotice error={personas.error} retry={() => personas.refetch()} />}
        <div className="personas">
          {personas.data?.map((p) => (
            <button key={p.id} type="button" className="persona" disabled={signIn.isPending}
              onClick={() => signIn.mutate(p.id)}>
              <span className="avatar" aria-hidden="true">{initials(p.name)}</span>
              <span>
                <strong>{p.name}</strong> <span className="muted">· {p.title}</span>
                <span className="what" style={{ display: "block" }}>{CAN[p.role as keyof typeof CAN]}</span>
              </span>
              <span aria-hidden="true">›</span>
            </button>
          ))}
        </div>
        {signIn.error && <ErrorNotice error={signIn.error} />}
      </section>
    </div>
  );
}
