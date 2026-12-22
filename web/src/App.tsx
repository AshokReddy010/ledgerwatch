import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { ErrorNotice, Loading } from "./components/States";
import { SessionProvider, useSessionQuery } from "./lib/session";
import Account from "./pages/Account";
import AlertDetail from "./pages/AlertDetail";
import Audit from "./pages/Audit";
import LoanBook from "./pages/LoanBook";
import LoanDetail from "./pages/LoanDetail";
import NotFound from "./pages/NotFound";
import Queue from "./pages/Queue";
import Reconciliation from "./pages/Reconciliation";
import ScoreApplication from "./pages/ScoreApplication";
import SignIn from "./pages/SignIn";
import Today from "./pages/Today";

export default function App() {
  const session = useSessionQuery();
  if (session.isPending) return <main style={{ padding: 28 }}><Loading label="Checking your session" /></main>;
  if (session.error) return <main style={{ padding: 28 }}><ErrorNotice error={session.error} retry={() => session.refetch()} /></main>;
  if (!session.data) return <SignIn />;
  return (
    <SessionProvider persona={session.data}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Today />} />
          <Route path="alerts" element={<Queue />} />
          <Route path="alerts/:alertId" element={<AlertDetail />} />
          <Route path="accounts/:accountId" element={<Account />} />
          <Route path="reconciliation" element={<Reconciliation />} />
          <Route path="credit" element={<LoanBook />} />
          <Route path="credit/loans/:loanId" element={<LoanDetail />} />
          <Route path="credit/score" element={<ScoreApplication />} />
          <Route path="audit" element={<Audit />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </SessionProvider>
  );
}
