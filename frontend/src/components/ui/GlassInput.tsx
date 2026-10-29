"use client";

import { useId, useState } from "react";

import { cn } from "@/lib/cn";

import { describedBy, Field, fieldBox, type FieldProps } from "./Field";
import { IconEye, IconEyeOff } from "./icons";

type Props = FieldProps & React.InputHTMLAttributes<HTMLInputElement> & { icon?: React.ReactNode };

/** Text input. type="password" gets a show/hide button. */
export function GlassInput({ label, hint, error, icon, type = "text", className, id, required, ...rest }: Props) {
  const auto = useId();
  const inputId = id ?? auto;
  const [shown, setShown] = useState(false);
  const isPassword = type === "password";
  return (
    <Field id={inputId} label={label} hint={hint} error={error} required={required}>
      <div className="relative">
        {icon && (
          <span className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-subtle">{icon}</span>
        )}
        <input
          id={inputId}
          type={isPassword && shown ? "text" : type}
          className={cn(fieldBox, "h-11 px-4", icon && "pl-10", isPassword && "pr-12", className)}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy(inputId, { hint, error })}
          required={required}
          {...rest}
        />
        {isPassword && (
          <button
            type="button"
            onClick={() => setShown((s) => !s)}
            className="absolute top-1/2 right-2 -translate-y-1/2 rounded-xl p-2 text-muted focus-ring hover:text-fg"
            aria-label={shown ? "Hide password" : "Show password"}
            aria-pressed={shown}
            aria-controls={inputId}
          >
            {shown ? <IconEyeOff /> : <IconEye />}
          </button>
        )}
      </div>
    </Field>
  );
}

type AreaProps = FieldProps & React.TextareaHTMLAttributes<HTMLTextAreaElement>;

export function GlassTextarea({ label, hint, error, className, id, required, rows = 4, ...rest }: AreaProps) {
  const auto = useId();
  const areaId = id ?? auto;
  return (
    <Field id={areaId} label={label} hint={hint} error={error} required={required}>
      <textarea
        id={areaId}
        rows={rows}
        className={cn(fieldBox, "resize-y px-4 py-3 leading-relaxed", className)}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(areaId, { hint, error })}
        required={required}
        {...rest}
      />
    </Field>
  );
}
