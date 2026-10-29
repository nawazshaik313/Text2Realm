import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSpinner } from "@/lib/auth";

import { SharedView } from "./view";

export const metadata: Metadata = { title: "Shared video", robots: { index: false } };

export default function SharedPage() {
  return (
    <Suspense fallback={<PageSpinner />}>
      <SharedView />
    </Suspense>
  );
}
