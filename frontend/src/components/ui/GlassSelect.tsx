"use client";

import { useId } from "react";

import { cn } from "@/lib/cn";

import { describedBy, Field, fieldBox, type FieldProps } from "./Field";
import { IconChevronDown } from "./icons";

export type Option = { value: string; label: string; disabled?: boolean; group?: string };

type Props = FieldProps & Omit<React.SelectHTMLAttributes<HTMLSelectElement>, "children"> & { options: Option[] };

/** A native <select> (best keyboard and screen-reader support) styled as glass. Options may be grouped. */
export function GlassSelect({ label, hint, error, options, className, id, required, ...rest }: Props) {
  const auto = useId();
  const selectId = id ?? auto;
  const groups = [...new Set(options.map((o) => o.group ?? ""))];
  const render = (o: Option) => (
    <option key={o.value} value={o.value} disabled={o.disabled}>
      {o.label}
    </option>
  );
  return (
    <Field id={selectId} label={label} hint={hint} error={error} required={required}>
      <div className="relative">
        <select
          id={selectId}
          className={cn(fieldBox, "h-11 appearance-none pr-10 pl-4", className)}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy(selectId, { hint, error })}
          required={required}
          {...rest}
        >
          {groups.map((g) =>
            g ? (
              <optgroup key={g} label={g}>
                {options.filter((o) => o.group === g).map(render)}
              </optgroup>
            ) : (
              options.filter((o) => !o.group).map(render)
            ),
          )}
        </select>
        <IconChevronDown className="pointer-events-none absolute top-1/2 right-3.5 -translate-y-1/2 text-muted" />
      </div>
    </Field>
  );
}
