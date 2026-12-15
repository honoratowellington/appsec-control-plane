import { useTranslation } from "react-i18next";
import { Route, Routes } from "react-router-dom";
import { MODULES } from "./modules";
import { Admin } from "./pages/Admin";
import { Audit } from "./pages/Audit";
import { Invite, stashInviteToken } from "./pages/Invite";
import { ModulePage } from "./pages/ModulePage";
import { NotFound } from "./pages/NotFound";
import { Overview } from "./pages/Overview";
import { SignIn } from "./pages/SignIn";
import { useSession } from "./session";
import { AppShell } from "./shell/AppShell";

const REAL_PAGES: Record<string, () => React.JSX.Element | null> = { admin: Admin, audit: Audit };

export function App() {
  const { t } = useTranslation();
  const { state, reload } = useSession();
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
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Overview />} />
        <Route path="/invite" element={<Invite />} />
        {MODULES.filter((m) => m.id !== "overview").map((m) => {
          const Page = REAL_PAGES[m.id];
          return <Route key={m.id} path={m.path} element={Page ? <Page /> : <ModulePage module={m} />} />;
        })}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
