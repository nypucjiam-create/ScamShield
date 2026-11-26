"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, ApiError, getOrgId, setOrgId, type Entitlements } from "./api";

export type Me = {
  user: {
    id: string;
    email: string;
    full_name: string;
    locale: string;
    theme: string;
    roles: string[];
    created_at: string;
    is_admin: boolean;
  };
  plan: { code: string; name: string; subject?: string; entitlements: Entitlements };
  organizations: { organization_id: string; name: string; slug: string; role: "owner" | "admin" | "member" }[];
  usage_today: number;
};

type SessionState = {
  me: Me | null;
  /** true until the first /auth/me answer (or failure) arrives */
  loading: boolean;
  orgId: string | null;
  org: Me["organizations"][number] | null;
  refresh: () => Promise<Me | null>;
  selectOrg: (id: string | null) => Promise<void>;
  logout: () => Promise<void>;
};

const Ctx = createContext<SessionState | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [orgId, setOrg] = useState<string | null>(null);

  const refresh = useCallback(async (): Promise<Me | null> => {
    try {
      // Validate the stored org against memberships first, using a personal-context call.
      const stored = getOrgId();
      const personal = await api<Me>("/auth/me", { personal: true });
      const valid = stored && personal.organizations.some((o) => o.organization_id === stored) ? stored : null;
      if (stored && !valid) setOrgId(null);
      const effective = valid ? await api<Me>("/auth/me") : personal;
      setMe(effective);
      setOrg(valid);
      return effective;
    } catch (e) {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
        setMe(null);
        setOrg(null);
        return null;
      }
      setMe(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Initial session fetch from the API (external system).
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh();
  }, [refresh]);

  const selectOrg = useCallback(
    async (id: string | null) => {
      setOrgId(id);
      setOrg(id);
      await refresh();
    },
    [refresh],
  );

  const logout = useCallback(async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } catch {
      /* cookies are cleared server-side when possible; continue regardless */
    }
    setOrgId(null);
    setMe(null);
    setOrg(null);
  }, []);

  const value = useMemo<SessionState>(
    () => ({
      me,
      loading,
      orgId,
      org: me?.organizations.find((o) => o.organization_id === orgId) ?? null,
      refresh,
      selectOrg,
      logout,
    }),
    [me, loading, orgId, refresh, selectOrg, logout],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): SessionState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useSession must be used inside <SessionProvider>");
  return v;
}

/** Feature check helper: modules allowed by the effective plan. */
export function canUse(me: Me | null, module: string): boolean {
  const mods = me?.plan.entitlements.modules;
  if (!me) return module === "url" || module === "message";
  return Array.isArray(mods) ? mods.includes(module) : false;
}
