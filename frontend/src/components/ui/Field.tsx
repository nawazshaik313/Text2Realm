// Shared label / hint / error layout for form controls.
import { cn } from "@/lib/cn";

import { IconAlert } from "./icons";

export type FieldProps = { label?: string; hint?: string; error?: string | null; required?: boolean };

export const fieldBox = cn(
  "w-full rounded-2xl border border-edge bg-field text-fg placeholder:text-subtle",
  "shadow-[inset_0_1px_2px_rgb(0_0_0/0.06)] backdrop-blur-md transition-colors",
  "focus:border-accent focus:outline-none focus-visible:ring-2 focus-visible:ring-ring/40",
  "disabled:cursor-not-allowed disabled:opacity-60",
  "aria-invalid:border-danger aria-invalid:focus-visible:ring-danger/30",
);

export function Field({
  id,
  label,
  hint,
  error,
  required,
  children,
}: FieldProps & { id: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label htmlFor={id} className="text-sm font-medium text-fg">
          {label}
          {required && (
            <span className="ml-0.5 text-danger" aria-hidden="true">
              *
            </span>
          )}
        </label>
      )}
      {children}
      {error ? (
        <p id={`${id}-error`} className="flex items-start gap-1.5 text-sm text-danger" role="alert">
          <IconAlert size={16} className="mt-0.5 shrink-0" />
          {error}
        </p>
      ) : hint ? (
        <p id={`${id}-hint`} className="text-sm text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

export function describedBy(id: string, { hint, error }: FieldProps) {
  return error ? `${id}-error` : hint ? `${id}-hint` : undefined;
}
