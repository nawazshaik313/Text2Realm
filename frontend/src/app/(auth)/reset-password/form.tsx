"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/app/Alert";
import { AuthCard } from "@/components/app/AuthCard";
import { passwordChecks, PasswordRules } from "@/components/app/PasswordRules";
import { GlassButton, GlassInput } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { User } from "@/lib/types";

export function ResetForm() {
  const token = useSearchParams().get("token") ?? "";
  const { setUser } = useAuth();
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<{ message: string; field?: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (password !== confirm) return setError({ message: "The two passwords are different.", field: "confirm" });
    setBusy(true);
    setError(null);
    try {
      setUser(await api<User>("/auth/reset", { method: "POST", json: { token, password } }));
      router.replace("/library");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { message: err.message, field: err.field }
          : { message: "Could not reset the password." },
      );
      setBusy(false);
    }
  }

  if (!token) {
    return (
      <AuthCard title="Link incomplete">
        <Alert>This reset link is missing its token. Open the full link from the email, or ask for a new one.</Alert>
        <GlassButton href="/forgot-password">Ask for a new link</GlassButton>
      </AuthCard>
    );
  }
  return (
    <AuthCard
      title="Choose a new password"
      subtitle="Every other device will be signed out."
      footer={
        <Link className="font-medium text-accent hover:underline" href="/forgot-password">
          Ask for a new link
        </Link>
      }
    >
      {error && error.field !== "password" && error.field !== "confirm" && <Alert>{error.message}</Alert>}
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        <div className="flex flex-col gap-2">
          <GlassInput
            label="New password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={error?.field === "password" ? error.message : null}
          />
          <PasswordRules password={password} />
        </div>
        <GlassInput
          label="Type it again"
          type="password"
          autoComplete="new-password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          error={error?.field === "confirm" ? error.message : null}
        />
        <GlassButton
          type="submit"
          fullWidth
          size="lg"
          loading={busy}
          disabled={!confirm || !passwordChecks(password).every((c) => c.ok)}
        >
          Save and sign in
        </GlassButton>
      </form>
    </AuthCard>
  );
}
