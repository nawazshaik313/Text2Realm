// Display preferences, stored in localStorage and applied to <html> before first paint.
export type ThemePref = "system" | "light" | "dark";
export type ReducePref = "system" | "on" | "off";
export type Prefs = { theme: ThemePref; transparency: ReducePref; motion: ReducePref };

export const PREFS_KEY = "t2v-prefs";
export const DEFAULT_PREFS: Prefs = { theme: "system", transparency: "system", motion: "system" };

// Runs inline in <head>. Keep it small, dependency-free and in sync with resolve() below.
export const PREFS_SCRIPT = `(function(){try{var p=JSON.parse(localStorage.getItem("${PREFS_KEY}")||"{}");var m=function(q){return window.matchMedia(q).matches};var d=document.documentElement;var t=p.theme==="light"||p.theme==="dark"?p.theme:(m("(prefers-color-scheme: dark)")?"dark":"light");var r=function(v,q){return v==="on"||(v!=="off"&&m(q))?"reduced":"normal"};d.setAttribute("data-theme",t);d.setAttribute("data-transparency",r(p.transparency,"(prefers-reduced-transparency: reduce)"));d.setAttribute("data-motion",r(p.motion,"(prefers-reduced-motion: reduce)"))}catch(e){}})()`;

export const QUERIES = {
  dark: "(prefers-color-scheme: dark)",
  transparency: "(prefers-reduced-transparency: reduce)",
  motion: "(prefers-reduced-motion: reduce)",
} as const;
export type MediaFlags = { dark: boolean; transparency: boolean; motion: boolean };

/** Same rules as PREFS_SCRIPT: an explicit choice wins, "system" follows the OS. */
export function resolve(prefs: Prefs, os: MediaFlags) {
  const reduced = (v: ReducePref, osOn: boolean) => (v === "on" || (v !== "off" && osOn) ? "reduced" : "normal");
  return {
    theme: prefs.theme === "system" ? (os.dark ? "dark" : "light") : prefs.theme,
    transparency: reduced(prefs.transparency, os.transparency),
    motion: reduced(prefs.motion, os.motion),
  } as const;
}

export function parsePrefs(raw: string | null): Prefs {
  try {
    const p = JSON.parse(raw || "{}");
    return {
      theme: ["light", "dark"].includes(p.theme) ? p.theme : "system",
      transparency: ["on", "off"].includes(p.transparency) ? p.transparency : "system",
      motion: ["on", "off"].includes(p.motion) ? p.motion : "system",
    };
  } catch {
    return DEFAULT_PREFS;
  }
}
