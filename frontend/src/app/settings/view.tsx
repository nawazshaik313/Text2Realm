"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Alert } from "@/components/app/Alert";
import { passwordChecks, PasswordRules } from "@/components/app/PasswordRules";
import { Badge, GlassButton, GlassCard, GlassInput, Modal, PreferencesMenu } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ClaudeStatus, User } from "@/lib/types";

type Msg = { tone: "error" | "success"; text: string; field?: string } | null;

function Section({
  id,
  title,
  description,
  children,
}: {
  id: string;
  title: string;
  description?: string;
  children: React.ReactNode;
}) {
  return (
    <GlassCard id={id} className="grid scroll-mt-24 gap-5 md:grid-cols-[14rem_1fr]">
      <div>
        <h2 className="font-semibold">{title}</h2>
        {description && <p className="mt-1 text-sm text-muted">{description}</p>}
      </div>
      <div className="flex min-w-0 flex-col gap-4">{children}</div>
    </GlassCard>
  );
}

const fail = (e: unknown): Msg =>
  e instanceof ApiError
    ? { tone: "error", text: e.message, field: e.field }
    : { tone: "error", text: "Something went wrong." };

function Profile() {
  const { user, setUser } = useAuth();
  const [name, setName] = useState(user!.name);
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      setUser(await api<User>("/auth/me", { method: "PATCH", json: { name } }));
      setMsg({ tone: "success", text: "Saved." });
    } catch (err) {
      setMsg(fail(err));
    }
    setBusy(false);
  }
  return (
    <Section id="profile" title="Profile">
      <form onSubmit={save} className="flex flex-col gap-4">
        <GlassInput label="Name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
        <GlassInput
          label="Email"
          value={user!.email}
          disabled
          hint={user!.google_linked ? "Linked to your Google account." : undefined}
        />
        {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
        <div>
          <GlassButton type="submit" loading={busy} disabled={!name.trim() || name === user!.name}>
            Save
          </GlassButton>
        </div>
      </form>
    </Section>
  );
}

function Password() {
  const { user, setUser } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      setUser(
        await api<User>("/auth/change-password", {
          method: "POST",
          json: { current_password: current, new_password: next },
        }),
      );
      setCurrent("");
      setNext("");
      setMsg({ tone: "success", text: "Password changed. Other devices were signed out." });
    } catch (err) {
      setMsg(fail(err));
    }
    setBusy(false);
  }
  return (
    <Section
      id="password"
      title="Password"
      description={
        user!.has_password
          ? "Changing it signs out every other device."
          : "You sign in with Google. Add a password to sign in with email too."
      }
    >
      <form onSubmit={save} className="flex flex-col gap-4">
        {user!.has_password && (
          <GlassInput
            label="Current password"
            type="password"
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            error={msg?.field === "current_password" ? msg.text : null}
          />
        )}
        <div className="flex flex-col gap-2">
          <GlassInput
            label="New password"
            type="password"
            autoComplete="new-password"
            value={next}
            onChange={(e) => setNext(e.target.value)}
            error={msg?.field === "new_password" || msg?.field === "password" ? msg.text : null}
          />
          <PasswordRules password={next} />
        </div>
        {msg && !msg.field && <Alert tone={msg.tone}>{msg.text}</Alert>}
        <div>
          <GlassButton type="submit" loading={busy} disabled={!passwordChecks(next).every((c) => c.ok)}>
            {user!.has_password ? "Change password" : "Set password"}
          </GlassButton>
        </div>
      </form>
    </Section>
  );
}

function ClaudeKey() {
  const [status, setStatus] = useState<ClaudeStatus | null>(null);
  const [key, setKey] = useState("");
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<{ claude: ClaudeStatus }>("/api/settings")
      .then((r) => setStatus(r.claude))
      .catch(() => {});
  }, []);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      setStatus(
        (await api<{ claude: ClaudeStatus }>("/api/settings/claude-key", { method: "PUT", json: { key } })).claude,
      );
      setKey("");
      setMsg({ tone: "success", text: "Saved. It is stored encrypted and never shown again." });
    } catch (err) {
      setMsg(fail(err));
    }
    setBusy(false);
  }
  async function remove() {
    setBusy(true);
    try {
      setStatus((await api<{ claude: ClaudeStatus }>("/api/settings/claude-key", { method: "DELETE" })).claude);
      setMsg({ tone: "success", text: "Key removed." });
    } catch (err) {
      setMsg(fail(err));
    }
    setBusy(false);
  }
  return (
    <Section
      id="claude"
      title="Claude API key (optional)"
      description="Used only for videos made with “Qwen, with Claude as backup”. Qwen-only videos never send anything to Claude."
    >
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {status?.user_key ? (
          <Badge tone="success" dot>
            Your key ends in …{status.user_key_last4}
          </Badge>
        ) : (
          <Badge>No key of your own</Badge>
        )}
        {status?.server_key && !status.user_key && (
          <span className="text-muted">This server has a shared key you can use.</span>
        )}
      </div>
      <form onSubmit={save} className="flex flex-col gap-4">
        <GlassInput
          label={status?.user_key ? "Replace key" : "Your key"}
          type="password"
          autoComplete="off"
          placeholder="sk-ant-…"
          value={key}
          onChange={(e) => setKey(e.target.value)}
          error={msg?.field === "key" ? msg.text : null}
          hint="Get one at console.anthropic.com. It is encrypted before it is saved."
        />
        {msg && msg.field !== "key" && <Alert tone={msg.tone}>{msg.text}</Alert>}
        <div className="flex gap-2">
          <GlassButton type="submit" loading={busy} disabled={key.trim().length < 20}>
            Save key
          </GlassButton>
          {status?.user_key && (
            <GlassButton variant="ghost" onClick={remove} disabled={busy}>
              Remove key
            </GlassButton>
          )}
        </div>
      </form>
    </Section>
  );
}

function Sessions() {
  const { logout } = useAuth();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  return (
    <Section id="sessions" title="Signed-in devices" description="Lost a laptop or used a shared computer?">
      <div>
        <GlassButton
          variant="secondary"
          loading={busy}
          onClick={async () => {
            setBusy(true);
            await logout(true);
            router.push("/login");
          }}
        >
          Log out everywhere
        </GlassButton>
      </div>
    </Section>
  );
}

function DeleteAccount() {
  const { user, setUser } = useAuth();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  async function confirm() {
    setBusy(true);
    setMsg(null);
    try {
      await api("/auth/me", { method: "DELETE", json: { confirm_email: email, password } });
      setUser(null);
      router.push("/");
    } catch (err) {
      setMsg(fail(err));
      setBusy(false);
    }
  }
  return (
    <Section
      id="delete"
      title="Delete account"
      description="Removes your account, every video and file, ratings and quiz answers."
    >
      <div>
        <GlassButton variant="danger" onClick={() => setOpen(true)}>
          Delete my account
        </GlassButton>
      </div>
      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title="Delete your account?"
        description="This cannot be undone. Download anything you want to keep first."
        footer={
          <>
            <GlassButton variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </GlassButton>
            <GlassButton
              variant="danger"
              loading={busy}
              onClick={confirm}
              disabled={email.trim().toLowerCase() !== user!.email}
            >
              Delete everything
            </GlassButton>
          </>
        }
      >
        <div className="flex flex-col gap-4">
          <GlassInput
            label={`Type ${user!.email} to confirm`}
            value={email}
            autoComplete="off"
            onChange={(e) => setEmail(e.target.value)}
            error={msg?.field === "confirm_email" ? msg.text : null}
          />
          {user!.has_password && (
            <GlassInput
              label="Your password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              error={msg?.field === "password" ? msg.text : null}
            />
          )}
          {msg && !msg.field && <Alert>{msg.text}</Alert>}
        </div>
      </Modal>
    </Section>
  );
}

export function SettingsView() {
  return (
    <main id="main" className="mx-auto flex w-full max-w-4xl flex-col gap-5 px-4 py-10">
      <h1 className="text-3xl font-semibold tracking-tight">Settings</h1>
      <Profile />
      <Password />
      <Section
        id="appearance"
        title="Appearance"
        description="“Same as system” follows your Mac’s Accessibility settings."
      >
        <PreferencesMenu />
      </Section>
      <ClaudeKey />
      <Sessions />
      <DeleteAccount />
    </main>
  );
}
