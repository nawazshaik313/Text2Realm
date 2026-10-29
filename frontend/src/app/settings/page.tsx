import type { Metadata } from "next";

import { RequireAuth } from "@/lib/auth";

import { SettingsView } from "./view";

export const metadata: Metadata = { title: "Settings" };

export default function SettingsPage() {
  return (
    <RequireAuth>
      <SettingsView />
    </RequireAuth>
  );
}
