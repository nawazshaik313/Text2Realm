import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSpinner } from "@/lib/auth";

import { LoginForm } from "./form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <Suspense fallback={<PageSpinner />}>
      <LoginForm />
    </Suspense>
  );
}
