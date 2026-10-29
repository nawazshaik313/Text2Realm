import type { Metadata } from "next";

import { RequireAuth } from "@/lib/auth";

import { DashboardView } from "./view";

export const metadata: Metadata = { title: "Dashboard" };

export default function DashboardPage() {
  return (
    <RequireAuth>
      <DashboardView />
    </RequireAuth>
  );
}
