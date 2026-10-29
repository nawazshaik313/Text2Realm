import type { Metadata } from "next";

import { RequireAuth } from "@/lib/auth";

import { LibraryView } from "./view";

export const metadata: Metadata = { title: "Library" };

export default function LibraryPage() {
  return (
    <RequireAuth>
      <LibraryView />
    </RequireAuth>
  );
}
