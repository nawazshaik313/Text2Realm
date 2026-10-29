"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Alert } from "@/components/app/Alert";
import { AuthCard, GoogleButton } from "@/components/app/AuthCard";
import { GlassButton, GlassInput } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { safeNext, useAuth } from "@/lib/auth";

export function LoginForm() {
  const { login, status } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<{ message: string; field?: string } | null>(
    params.get("error") ? { message: params.get("error")! } : null,
  );
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (status === "signed-in") router.replace(next);
  }, [status, next, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      router.replace(next);
    } catch (err) {
      setError(err instanceof ApiError ? { message: err.message, field: err.field } : { message: "Sign-in failed." });
      setBusy(false);
    }
  }

  const general = error && !["email", "password"].includes(error.field ?? "") ? error.message : null;
  return (
    <AuthCard
      title="Welcome back"
      subtitle="Sign in to make and watch your videos."
      footer={
        <>
          New here?{" "}
          <Link className="font-medium text-accent hover:underline" href={`/signup?next=${encodeURIComponent(next)}`}>
            Create an account
          </Link>
        </>
      }
    >
      <GoogleButton next={next} />
      {general && <Alert>{general}</Alert>}
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        <GlassInput
          label="Email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={error?.field === "email" ? error.message : null}
        />
        <GlassInput
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={error?.field === "password" ? error.message : null}
        />
        <div className="-mt-1 text-right text-sm">
          <Link href="/forgot-password" className="text-accent hover:underline">
            Forgot password?
          </Link>
        </div>
        <GlassButton type="submit" fullWidth size="lg" loading={busy} disabled={!email || !password}>
          Sign in
        </GlassButton>
      </form>
    </AuthCard>
  );
}
