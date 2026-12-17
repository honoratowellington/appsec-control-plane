import { useTranslation } from "react-i18next";
import { Route, Routes } from "react-router-dom";
import { DialogProvider } from "./components/Dialog";
import { ToastProvider } from "./components/Toast";
import { usePageTitle } from "./components/usePageTitle";
import { MODULES } from "./modules";
import { Admin } from "./pages/Admin";
import { OwnerConsole } from "./owner/OwnerConsole";
import { Audit } from "./pages/Audit";
import { CodeAnalysis } from "./pages/CodeAnalysis";
import { FindingDetail } from "./pages/FindingDetail";
import { Findings } from "./pages/Findings";
import { Consultant } from "./pages/Consultant";
import { GettingStarted } from "./pages/GettingStarted";
import { Help } from "./pages/Help";
import { Inventory } from "./pages/Inventory";
import { Metrics } from "./pages/Metrics";
import { Invite, stashInviteToken } from "./pages/Invite";
import { ModulePage } from "./pages/ModulePage";
import { NotFound } from "./pages/NotFound";
import { Overview } from "./pages/Overview";
import { OverviewStats } from "./pages/OverviewStats";
import { RecentActivity } from "./pages/RecentActivity";
import { Policies } from "./pages/Policies";
import { SignIn } from "./pages/SignIn";
import { SystemDetail } from "./pages/SystemDetail";
import { Systems } from "./pages/Systems";
import { useSession } from "./session";
import { AppShell } from "./shell/AppShell";

const REAL_PAGES: Record<string, () => React.JSX.Element | null> = {
  admin: Admin, audit: Audit, systems: Systems, inventory: Inventory, policies: Policies, help: Help,
  findings: Findings, scans: CodeAnalysis, metrics: Metrics,
};

export function App() {
  const { t } = useTranslation();
  const { state, reload } = useSession();
  usePageTitle();
  if (state.kind === "loading") return <p role="status" className="state centered">{t("state.loading")}</p>;
  if (state.kind === "anonymous") {
    stashInviteToken();
    return <SignIn />;
  }
  if (state.kind === "error") {
    return (
      <div role="alert" className="state state--error centered">
        <p>{t("state.error")}</p>
        <button type="button" onClick={() => void reload()}>{t("state.retry")}</button>
      </div>
    );
  }
  return (
    <DialogProvider>
    <ToastProvider>
    <Routes>
      <Route path="/owner/*" element={<OwnerConsole />} />
      <Route element={<AppShell />}>
        <Route path="/consultant" element={<Consultant />} />
        <Route index element={<Overview extra={<><OverviewStats /><GettingStarted /><RecentActivity /></>} />} />
        <Route path="/help/:id" element={<Help />} />
        <Route path="/invite" element={<Invite />} />
        <Route path="/systems/:id" element={<SystemDetail />} />
        <Route path="/findings/:id" element={<FindingDetail />} />
        {MODULES.filter((m) => m.id !== "overview").map((m) => {
          const Page = REAL_PAGES[m.id];
          return <Route key={m.id} path={m.path} element={Page ? <Page /> : <ModulePage module={m} />} />;
        })}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
    </ToastProvider>
    </DialogProvider>
  );
}
