"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Alert } from "@/components/app/Alert";
import { AuthCard, GoogleButton } from "@/components/app/AuthCard";
import { passwordChecks, PasswordRules } from "@/components/app/PasswordRules";
import { GlassButton, GlassInput } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { safeNext, useAuth } from "@/lib/auth";

export function SignupForm() {
  const { signup, status } = useAuth();
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"), "/create");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<{ message: string; field?: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (status === "signed-in") router.replace(next);
  }, [status, next, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signup(name, email, password);
      router.replace(next);
    } catch (err) {
      setError(err instanceof ApiError ? { message: err.message, field: err.field } : { message: "Sign-up failed." });
      setBusy(false);
    }
  }

  const fieldErr = (f: string) => (error?.field === f ? error.message : null);
  const general = error && !["name", "email", "password"].includes(error.field ?? "") ? error.message : null;
  return (
    <AuthCard
      title="Create your account"
      subtitle="Videos are made on this computer with a local model. Free, private."
      footer={
        <>
          Already have an account?{" "}
          <Link className="font-medium text-accent hover:underline" href={`/login?next=${encodeURIComponent(next)}`}>
            Sign in
          </Link>
        </>
      }
    >
      <GoogleButton next={next} />
      {general && <Alert>{general}</Alert>}
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        <GlassInput
          label="Name"
          autoComplete="name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={fieldErr("name")}
        />
        <GlassInput
          label="Email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={fieldErr("email")}
        />
        <div className="flex flex-col gap-2">
          <GlassInput
            label="Password"
            type="password"
            autoComplete="new-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={fieldErr("password")}
          />
          <PasswordRules password={password} />
        </div>
        <GlassButton
          type="submit"
          fullWidth
          size="lg"
          loading={busy}
          disabled={!email || !passwordChecks(password).every((c) => c.ok)}
        >
          Create account
        </GlassButton>
      </form>
    </AuthCard>
  );
}
