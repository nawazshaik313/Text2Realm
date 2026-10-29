"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { api } from "./api";
import type { User } from "./types";

type Status = "loading" | "signed-in" | "signed-out";
type Ctx = {
  user: User | null;
  status: Status;
  setUser: (u: User | null) => void;
  login: (email: string, password: string) => Promise<User>;
  signup: (name: string, email: string, password: string) => Promise<User>;
  logout: (everywhere?: boolean) => Promise<void>;
};

const AuthContext = createContext<Ctx | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUserState] = useState<User | null>(null);
  const [status, setStatus] = useState<Status>("loading");

  const setUser = useCallback((u: User | null) => {
    setUserState(u);
    setStatus(u ? "signed-in" : "signed-out");
  }, []);

  useEffect(() => {
    let alive = true;
    api<User>("/auth/me")
      .then((u) => alive && setUser(u))
      .catch(() => alive && setUser(null));
    return () => {
      alive = false;
    };
  }, [setUser]);

  const login = useCallback(
    async (email: string, password: string) => {
      const u = await api<User>("/auth/login", { method: "POST", json: { email, password } });
      setUser(u);
      return u;
    },
    [setUser],
  );

  const signup = useCallback(
    async (name: string, email: string, password: string) => {
      const u = await api<User>("/auth/signup", { method: "POST", json: { name, email, password } });
      setUser(u);
      return u;
    },
    [setUser],
  );

  const logout = useCallback(
    async (everywhere = false) => {
      await api(everywhere ? "/auth/logout-all" : "/auth/logout", { method: "POST" }).catch(() => {});
      setUser(null);
    },
    [setUser],
  );

  return (
    <AuthContext.Provider value={{ user, status, setUser, login, signup, logout }}>{children}</AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

/** Shows children only to a signed-in user; others go to /login and come back afterwards. */
export function RequireAuth({ children, fallback }: { children: React.ReactNode; fallback?: React.ReactNode }) {
  const { status } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  useEffect(() => {
    if (status === "signed-out") router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [status, router, pathname]);
  if (status !== "signed-in") return <>{fallback ?? <PageSpinner />}</>;
  return <>{children}</>;
}

export function PageSpinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex min-h-[40vh] items-center justify-center" role="status" aria-live="polite">
      <span
        className="size-8 animate-spin rounded-full border-2 border-accent border-t-transparent"
        aria-hidden="true"
      />
      <span className="sr-only">{label}…</span>
    </div>
  );
}

/** Only own pages after login: never //other.site or https://other.site. */
export function safeNext(next: string | null | undefined, fallback = "/library") {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.includes("\\") ? next : fallback;
}
