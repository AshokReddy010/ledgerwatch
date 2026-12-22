import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type S = components["schemas"];

/** Every call is same-origin with the session cookie; changes carry the header the API requires against CSRF. */
export const api = createClient<paths>({
  baseUrl: typeof window === "undefined" ? "" : window.location.origin,
  credentials: "same-origin",
  headers: { "X-LedgerWatch-Client": "console" },
  fetch: (request) => globalThis.fetch(request), // looked up per call, so tests and wrappers can replace it
});

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly requestId: string | null,
  ) {
    super(message);
  }
}

function describe(error: unknown, status: number): string {
  if (error && typeof error === "object" && "detail" in error) {
    const detail = (error as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length) {
      const first = detail[0] as { msg?: string; loc?: unknown[] };
      const field = first.loc?.slice(-1)[0];
      return `${field ? `${String(field).replaceAll("_", " ")}: ` : ""}${first.msg ?? "invalid value"}`;
    }
  }
  if (status === 0) return "The console can't reach the server. Check your connection and try again.";
  return `The server answered ${status}.`;
}

/** Turn an openapi-fetch result into data or a thrown ApiError with the server's own explanation. */
export async function unwrap<T>(call: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  let result: { data?: T; error?: unknown; response: Response };
  try {
    result = await call;
  } catch {
    throw new ApiError(describe(null, 0), 0, null);
  }
  const { data, error, response } = result;
  if (!response.ok || error !== undefined) {
    throw new ApiError(describe(error, response.status), response.status, response.headers.get("X-Request-ID"));
  }
  return data as T;
}
