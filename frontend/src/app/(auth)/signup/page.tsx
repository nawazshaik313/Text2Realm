import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSpinner } from "@/lib/auth";

import { SignupForm } from "./form";

export const metadata: Metadata = { title: "Create an account" };

export default function SignupPage() {
  return (
    <Suspense fallback={<PageSpinner />}>
      <SignupForm />
    </Suspense>
  );
}
