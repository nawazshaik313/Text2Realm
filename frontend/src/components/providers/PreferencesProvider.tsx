"use client";

import { MotionConfig } from "framer-motion";
import { createContext, useCallback, useContext, useEffect, useMemo, useSyncExternalStore } from "react";

import { useHydrated } from "@/lib/hydrated";
import { parsePrefs, PREFS_KEY, QUERIES, resolve, type MediaFlags, type Prefs } from "@/lib/prefs";

type Ctx = { prefs: Prefs; resolved: ReturnType<typeof resolve>; setPrefs: (p: Partial<Prefs>) => void };

const PrefsContext = createContext<Ctx | null>(null);
const listeners = new Set<() => void>();

// Saved choices (localStorage) and OS settings (media queries) are both external stores: read them with
// useSyncExternalStore so the server render and the first browser render agree, then update live.
function subscribeStored(cb: () => void) {
  listeners.add(cb);
  window.addEventListener("storage", cb); // other tabs
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
}
function readStored() {
  try {
    return localStorage.getItem(PREFS_KEY) ?? "";
  } catch {
    return "";
  }
}

function subscribeMedia(cb: () => void) {
  const lists = Object.values(QUERIES).map((q) => window.matchMedia(q));
  lists.forEach((l) => l.addEventListener("change", cb));
  return () => lists.forEach((l) => l.removeEventListener("change", cb));
}
function readMedia() {
  return Object.values(QUERIES)
    .map((q) => (window.matchMedia(q).matches ? "1" : "0"))
    .join("");
}

export function PreferencesProvider({ children }: { children: React.ReactNode }) {
  // false while hydrating (server values in use): the inline script already set <html> correctly, don't undo it
  const live = useHydrated();
  const raw = useSyncExternalStore(subscribeStored, readStored, () => "");
  const media = useSyncExternalStore(subscribeMedia, readMedia, () => "000");
  const prefs = useMemo(() => parsePrefs(raw), [raw]);
  const resolved = useMemo(() => {
    const os: MediaFlags = { dark: media[0] === "1", transparency: media[1] === "1", motion: media[2] === "1" };
    return resolve(prefs, os);
  }, [prefs, media]);

  useEffect(() => {
    if (!live) return;
    const d = document.documentElement;
    d.setAttribute("data-theme", resolved.theme);
    d.setAttribute("data-transparency", resolved.transparency);
    d.setAttribute("data-motion", resolved.motion);
  }, [live, resolved]);

  const setPrefs = useCallback((p: Partial<Prefs>) => {
    try {
      localStorage.setItem(PREFS_KEY, JSON.stringify({ ...parsePrefs(readStored()), ...p }));
    } catch {}
    listeners.forEach((l) => l());
  }, []);

  return (
    <PrefsContext.Provider value={{ prefs, resolved, setPrefs }}>
      <MotionConfig reducedMotion={resolved.motion === "reduced" ? "always" : "never"}>{children}</MotionConfig>
    </PrefsContext.Provider>
  );
}

export function usePreferences() {
  const ctx = useContext(PrefsContext);
  if (!ctx) throw new Error("usePreferences must be used inside PreferencesProvider");
  return ctx;
}
