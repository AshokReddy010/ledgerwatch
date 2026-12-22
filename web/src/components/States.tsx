import type { ReactNode } from "react";
import { ApiError } from "../api/client";

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div className="skeleton" role="status" aria-live="polite">
      <span className="visually-hidden">{label}…</span>
    </div>
  );
}

export function ErrorNotice({ error, retry }: { error: unknown; retry?: () => void }) {
  const message = error instanceof Error ? error.message : "Something went wrong.";
  const ref = error instanceof ApiError && error.requestId ? error.requestId : null;
  return (
    <div className="notice error" role="alert">
      {message}
      {ref && <span className="muted"> Reference {ref}.</span>}{" "}
      {retry && (
        <button type="button" className="ghost" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

/** Render a query's three states the same way everywhere. */
export function QueryView<T>({
  query,
  children,
  label,
}: {
  query: { data: T | undefined; error: unknown; isPending: boolean; refetch: () => unknown };
  children: (data: T) => ReactNode;
  label?: string;
}) {
  if (query.isPending) return <Loading label={label} />;
  if (query.error) return <ErrorNotice error={query.error} retry={() => query.refetch()} />;
  return <>{children(query.data as T)}</>;
}
