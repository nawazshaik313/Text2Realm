"use client";

import { useEffect, useState } from "react";

import { GlassButton, GlassCard, IconGoogle } from "@/components/ui";
import { api, API_URL } from "@/lib/api";

export function AuthCard({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  return (
    <main id="main" className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-4 py-10">
      <GlassCard variant="strong" padding="lg" className="flex flex-col gap-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
        </div>
        {children}
      </GlassCard>
      {footer && <div className="mt-5 text-center text-sm text-muted">{footer}</div>}
    </main>
  );
}

/** "Continue with Google", shown only when the server has Google credentials. A full-page redirect, not fetch. */
export function GoogleButton({ next }: { next: string }) {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    api<{ google: boolean }>("/auth/providers")
      .then((p) => setEnabled(p.google))
      .catch(() => {});
  }, []);
  if (!enabled) return null;
  return (
    <>
      <GlassButton
        variant="secondary"
        fullWidth
        icon={<IconGoogle />}
        href={`${API_URL}/auth/google/login?next=${encodeURIComponent(next)}`}
      >
        Continue with Google
      </GlassButton>
      <div className="flex items-center gap-3 text-xs text-subtle" aria-hidden="true">
        <span className="h-px flex-1 bg-edge" />
        or
        <span className="h-px flex-1 bg-edge" />
      </div>
    </>
  );
}
