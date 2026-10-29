"use client";

import { usePreferences } from "@/components/providers/PreferencesProvider";
import type { ReducePref, ThemePref } from "@/lib/prefs";

import { GlassSelect } from "./GlassSelect";
import { IconMoon, IconSun } from "./icons";

/** Theme, reduced transparency and reduced motion. "System" follows the Mac's Accessibility settings. */
export function PreferencesMenu() {
  const { prefs, setPrefs } = usePreferences();
  const reduce = [
    { value: "system", label: "Same as system" },
    { value: "on", label: "On" },
    { value: "off", label: "Off" },
  ];
  return (
    <div className="grid gap-4 sm:grid-cols-3">
      <GlassSelect
        label="Theme"
        value={prefs.theme}
        onChange={(e) => setPrefs({ theme: e.target.value as ThemePref })}
        options={[
          { value: "system", label: "Same as system" },
          { value: "light", label: "Light" },
          { value: "dark", label: "Dark" },
        ]}
      />
      <GlassSelect
        label="Reduce transparency"
        value={prefs.transparency}
        onChange={(e) => setPrefs({ transparency: e.target.value as ReducePref })}
        options={reduce}
      />
      <GlassSelect
        label="Reduce motion"
        value={prefs.motion}
        onChange={(e) => setPrefs({ motion: e.target.value as ReducePref })}
        options={reduce}
      />
    </div>
  );
}

/** One-click light/dark switch for the header. */
export function ThemeToggle() {
  const { resolved, setPrefs } = usePreferences();
  const dark = resolved.theme === "dark";
  return (
    <button
      type="button"
      onClick={() => setPrefs({ theme: dark ? "light" : "dark" })}
      aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
      className="flex size-10 items-center justify-center rounded-2xl text-fg glass focus-ring"
    >
      {dark ? <IconSun /> : <IconMoon />}
    </button>
  );
}
