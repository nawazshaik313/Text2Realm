"use client";

import Link from "next/link";
import { useState } from "react";

import { Alert } from "@/components/app/Alert";
import { AuthCard } from "@/components/app/AuthCard";
import { GlassButton, GlassInput } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api<{ message: string }>("/auth/forgot", { method: "POST", json: { email } });
      setSent(r.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not send the link.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard
      title="Reset your password"
      subtitle="We will email you a link to choose a new password."
      footer={
        <Link className="font-medium text-accent hover:underline" href="/login">
          Back to sign in
        </Link>
      }
    >
      {sent ? (
        <Alert tone="success">
          {sent}
          <p className="mt-1 text-xs opacity-80">
            Running locally without email set up? The link is printed in the terminal running <code>make dev</code>.
          </p>
        </Alert>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
          {error && <Alert>{error}</Alert>}
          <GlassInput
            label="Email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <GlassButton type="submit" fullWidth size="lg" loading={busy} disabled={!email}>
            Send reset link
          </GlassButton>
        </form>
      )}
    </AuthCard>
  );
}
