import { type QueryClient, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, type ReactNode } from "react";
import { api, unwrap, type S } from "../api/client";

type Persona = S["PersonaOut"];
const SessionContext = createContext<Persona | null>(null);

export function useSessionQuery() {
  return useQuery({
    queryKey: ["session"],
    queryFn: async () => (await unwrap(api.GET("/api/session"))).persona ?? null,
    staleTime: 5 * 60_000,
  });
}

export function SessionProvider({ persona, children }: { persona: Persona; children: ReactNode }) {
  return <SessionContext.Provider value={persona}>{children}</SessionContext.Provider>;
}

export function usePersona(): Persona {
  const p = useContext(SessionContext);
  if (!p) throw new Error("usePersona outside a signed-in page");
  return p;
}

/** Forget everything cached for the previous person, keeping the session query the app is subscribed to. */
export function resetForPersona(qc: QueryClient, persona: Persona | null) {
  qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "session" });
  qc.setQueryData(["session"], persona);
}

export function useSignOut() {
  const qc = useQueryClient();
  return async () => {
    await api.DELETE("/api/session");
    resetForPersona(qc, null);
  };
}
