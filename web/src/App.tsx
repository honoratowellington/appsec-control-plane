import { Route, Routes } from "react-router-dom";
import { MODULES } from "./modules";
import { ModulePage } from "./pages/ModulePage";
import { NotFound } from "./pages/NotFound";
import { Overview } from "./pages/Overview";
import { AppShell } from "./shell/AppShell";

export function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Overview />} />
        {MODULES.filter((m) => m.id !== "overview").map((m) => (
          <Route key={m.id} path={m.path} element={<ModulePage module={m} />} />
        ))}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
