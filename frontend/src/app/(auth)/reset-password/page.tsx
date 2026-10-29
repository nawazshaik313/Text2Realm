import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSpinner } from "@/lib/auth";

import { ResetForm } from "./form";

export const metadata: Metadata = { title: "Choose a new password" };

export default function ResetPage() {
  return (
    <Suspense fallback={<PageSpinner />}>
      <ResetForm />
    </Suspense>
  );
}
