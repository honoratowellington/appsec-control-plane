import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError, type Me, type Org } from "./api";

type State =
  | { kind: "loading" }
  | { kind: "anonymous" }
  | { kind: "error" }
  | { kind: "ready"; me: Me };

interface Session {
  state: State;
  org: Org | null;
  selectOrg: (id: string) => void;
  reload: () => Promise<void>;
  logout: () => Promise<void>;
}

const Ctx = createContext<Session | null>(null);
const ORG_KEY = "acp.org";

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [orgId, setOrgId] = useState<string | null>(() => localStorage.getItem(ORG_KEY));

  const reload = useCallback(async () => {
    try {
      setState({ kind: "ready", me: await api<Me>("GET", "/v1/me") });
    } catch (e) {
      setState(e instanceof ApiError && e.status === 401 ? { kind: "anonymous" } : { kind: "error" });
    }
  }, []);

  useEffect(() => void reload(), [reload]);

  const org = useMemo(() => {
    if (state.kind !== "ready") return null;
    const orgs = state.me.organizations;
    return orgs.find((o) => o.id === orgId) ?? orgs[0] ?? null;
  }, [state, orgId]);

  const selectOrg = useCallback((id: string) => {
    localStorage.setItem(ORG_KEY, id);
    setOrgId(id);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api("POST", "/auth/logout");
    } finally {
      setState({ kind: "anonymous" });
    }
  }, []);

  const value = useMemo(() => ({ state, org, selectOrg, reload, logout }), [state, org, selectOrg, reload, logout]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): Session {
  const s = useContext(Ctx);
  if (!s) throw new Error("SessionProvider missing");
  return s;
}

/** For tests and previews: a fixed session without network. */
export function StaticSession({ value, children }: { value: Session; children: ReactNode }) {
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
