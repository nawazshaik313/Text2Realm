import { IconCheck } from "@/components/ui";
import { cn } from "@/lib/cn";

// Same rules as backend/app/security.py password_problems().
export function passwordChecks(p: string) {
  return [
    { ok: p.length >= 8, label: "At least 8 characters" },
    { ok: /[A-Za-z]/.test(p) && /\d/.test(p), label: "A letter and a number" },
  ];
}

export function PasswordRules({ password }: { password: string }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs" aria-label="Password rules">
      {passwordChecks(password).map((c) => (
        <li key={c.label} className={cn("flex items-center gap-1", c.ok ? "text-success" : "text-muted")}>
          <IconCheck size={14} className={c.ok ? "" : "opacity-30"} />
          {c.label}
          <span className="sr-only">{c.ok ? ": done" : ": not yet"}</span>
        </li>
      ))}
    </ul>
  );
}
