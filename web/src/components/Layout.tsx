import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { api, unwrap } from "../api/client";
import { usePersona, useSignOut } from "../lib/session";
import { ThemeToggle } from "./Theme";

function Mark() {
  return (
    <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">
      <rect x="1" y="1" width="26" height="26" rx="5" fill="#3fb3a6" />
      <path d="M7 8v12h6M15 8l2 12 2.5-8 2.5 8 2-12" stroke="#0b1a1f" strokeWidth="2.2" fill="none" strokeLinejoin="round" />
    </svg>
  );
}

export function initials(name: string) {
  return name.split(" ").map((p) => p[0]).join("").slice(0, 2);
}

export default function Layout() {
  const persona = usePersona();
  const signOut = useSignOut();
  const navigate = useNavigate();
  const [lookup, setLookup] = useState("");
  const overview = useQuery({ queryKey: ["overview"], queryFn: () => unwrap(api.GET("/api/overview")) });
  const open = overview.data?.alerts_by_status.find((s) => s.key === "open")?.count;
  const compliance = persona.role === "compliance";

  function go(e: FormEvent) {
    e.preventDefault();
    const id = lookup.trim();
    if (/^\d+$/.test(id)) {
      navigate(`/accounts/${id}`);
      setLookup("");
    }
  }

  return (
    <div className="shell">
      <a className="skip-link" href="#main">Skip to content</a>
      <aside className="rail" aria-label="Desks">
        <Link className="brand" to="/">
          <Mark />
          <span>
            LedgerWatch<small>Operations console</small>
          </span>
        </Link>
        <nav className="nav">
          <NavLink to="/" end>Today</NavLink>
          <NavLink to="/alerts">
            Alert queue {open != null && <span className="count" aria-label={`${open} open`}>{open}</span>}
          </NavLink>
          <NavLink to="/reconciliation">Reconciliation</NavLink>
          <NavLink to="/credit" end>Loan book</NavLink>
          <NavLink to="/credit/score">Score an application</NavLink>
          {compliance && <NavLink to="/audit">Audit trail</NavLink>}
        </nav>
        <div className="rail-foot">
          {overview.data && (
            <span>
              Data {overview.data.build.data_from.slice(0, 4)}–{overview.data.build.data_to.slice(0, 4)} · build{" "}
              <span className="mono">{overview.data.build.revision}</span>
            </span>
          )}
          <ThemeToggle />
        </div>
      </aside>

      <header className="topbar">
        <form className="lookup" role="search" onSubmit={go}>
          <label className="visually-hidden" htmlFor="lookup">Account number</label>
          <input id="lookup" inputMode="numeric" placeholder="Account number" value={lookup}
            onChange={(e) => setLookup(e.target.value)} />
          <button type="submit">Open</button>
        </form>
        <div className="who">
          <div>
            <div className="name">{persona.name}</div>
            <div className="title">{persona.title}</div>
          </div>
          <span className="avatar" aria-hidden="true">{initials(persona.name)}</span>
          <button type="button" onClick={async () => { await signOut(); navigate("/"); }}>Sign out</button>
        </div>
      </header>

      <div className={`role-banner${compliance ? " compliance" : ""}`} role="note">
        {compliance ? (
          <span>
            <strong>Compliance view.</strong> Birth dates, gender and counterparty account numbers are shown in full;
            each account you open is recorded in the audit trail.
          </span>
        ) : (
          <span>
            <strong>{persona.region ? `${persona.region} only.` : "All regions."}</strong> Birth dates show the year only,
            gender is hidden and counterparty account numbers show their last three digits.
          </span>
        )}
      </div>

      <main id="main" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}
