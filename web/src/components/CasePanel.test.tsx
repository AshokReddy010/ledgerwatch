import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { S } from "../api/client";
import { CasePanel } from "./CasePanel";

function detail(c: Partial<S["CaseOut"]>): S["AlertDetail"] {
  return {
    case: { status: "in_review", owner: "jnovak", owner_name: "Jana Novák", escalated_by: null, note: null, version: 1,
      updated_at: null, allowed_actions: ["release", "close", "escalate"], ...c },
    events: [],
  } as unknown as S["AlertDetail"];
}

function renderPanel(d: S["AlertDetail"]) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <CasePanel alertId="abc" detail={d} />
    </QueryClientProvider>,
  );
}

afterEach(() => vi.restoreAllMocks());

it("offers only the actions the server allows", () => {
  renderPanel(detail({ allowed_actions: ["claim"], status: "open", owner: null, owner_name: null }));
  expect(screen.getByRole("button", { name: "Claim" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Escalate/ })).not.toBeInTheDocument();
});

it("asks for a reason of at least 20 characters and sends the version it was based on", async () => {
  const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ status: "closed", version: 2, allowed_actions: [] }), {
      status: 200, headers: { "Content-Type": "application/json" },
    }),
  );
  const user = userEvent.setup();
  renderPanel(detail({}));
  await user.click(screen.getByRole("button", { name: "Close, no further action" }));
  const submit = screen.getByRole("button", { name: "Close, no further action" });
  expect(submit).toBeDisabled();
  await user.type(screen.getByRole("textbox"), "Too short");
  expect(submit).toBeDisabled();
  await user.type(screen.getByRole("textbox"), " but now it explains the evidence");
  expect(submit).toBeEnabled();
  await user.click(submit);
  expect(await screen.findByText("Case closed.")).toBeInTheDocument();
  const request = fetchMock.mock.calls[0]![0] as Request;
  expect(request.headers.get("X-LedgerWatch-Client")).toBe("console");
  expect(await request.json()).toMatchObject({ action: "close", version: 1 });
});

it("explains a conflict in the server's words", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ detail: "Someone else changed this case while you were working on it." }), {
      status: 409, headers: { "Content-Type": "application/json" },
    }),
  );
  const user = userEvent.setup();
  renderPanel(detail({}));
  await user.click(screen.getByRole("button", { name: "Release to queue" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Someone else changed this case");
});
