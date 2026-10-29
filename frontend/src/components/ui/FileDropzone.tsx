"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useId, useRef, useState } from "react";

import { cn } from "@/lib/cn";

import { IconFile, IconUpload, IconX } from "./icons";

type Props = {
  files: File[];
  onFilesChange: (files: File[]) => void;
  accept?: string[]; // extensions, e.g. [".pdf", ".png"]
  maxFiles?: number;
  maxSizeMB?: number;
  label?: string;
  hint?: string;
  disabled?: boolean;
};

export function formatBytes(n: number) {
  return n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`;
}

/** Drop files or pick them (click, Enter or Space). Wrong types and too-large files are explained, not silently dropped. */
export function FileDropzone({
  files,
  onFilesChange,
  accept = [],
  maxFiles = 10,
  maxSizeMB = 50,
  label = "Study material",
  hint,
  disabled,
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const id = useId();
  const [over, setOver] = useState(false);
  const [problems, setProblems] = useState<string[]>([]);

  const add = (incoming: FileList | File[]) => {
    const errs: string[] = [];
    const next = [...files];
    for (const f of Array.from(incoming)) {
      const ext = "." + (f.name.split(".").pop() ?? "").toLowerCase();
      if (accept.length && !accept.includes(ext)) errs.push(`${f.name}: this file type is not supported`);
      else if (f.size > maxSizeMB * 1024 * 1024) errs.push(`${f.name}: larger than ${maxSizeMB} MB`);
      else if (next.length >= maxFiles) errs.push(`Only ${maxFiles} files per video; ${f.name} was not added`);
      else if (!next.some((x) => x.name === f.name && x.size === f.size)) next.push(f);
    }
    setProblems(errs);
    onFilesChange(next);
  };

  return (
    <div className="flex flex-col gap-2">
      <span id={`${id}-label`} className="text-sm font-medium">
        {label}
      </span>
      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-labelledby={`${id}-label`}
        aria-describedby={`${id}-hint`}
        aria-disabled={disabled || undefined}
        onClick={() => !disabled && inputRef.current?.click()}
        onKeyDown={(e) => {
          if (!disabled && (e.key === "Enter" || e.key === " ")) {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          if (!disabled) add(e.dataTransfer.files);
        }}
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-glass border-2 border-dashed px-6 py-8 text-center focus-ring glass-subtle transition",
          over ? "border-accent bg-accent-soft" : "border-edge hover:border-accent/60",
          disabled && "cursor-not-allowed opacity-60",
        )}
      >
        <span className="flex size-11 items-center justify-center rounded-2xl bg-accent-soft text-accent">
          <IconUpload />
        </span>
        <p className="text-sm font-medium">{over ? "Drop to add" : "Drop files here or click to choose"}</p>
        <p id={`${id}-hint`} className="text-xs text-muted">
          {hint ??
            `${accept.join(", ").toUpperCase().replaceAll(".", "")} · up to ${maxFiles} files · ${maxSizeMB} MB each`}
        </p>
        <input
          ref={inputRef}
          type="file"
          multiple
          hidden
          accept={accept.join(",")}
          disabled={disabled}
          onChange={(e) => {
            if (e.target.files) add(e.target.files);
            e.target.value = "";
          }}
        />
      </div>
      {problems.length > 0 && (
        <ul role="alert" className="text-sm text-danger">
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}
      <ul className="flex flex-col gap-2" aria-label="Chosen files">
        <AnimatePresence initial={false}>
          {files.map((f) => (
            <motion.li
              key={f.name + f.size}
              layout
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, x: 12 }}
              className="flex items-center gap-3 rounded-2xl px-3 py-2 glass"
            >
              <IconFile className="shrink-0 text-accent" />
              <span className="min-w-0 flex-1 truncate text-sm">{f.name}</span>
              <span className="text-xs text-muted tabular-nums">{formatBytes(f.size)}</span>
              <button
                type="button"
                disabled={disabled}
                aria-label={`Remove ${f.name}`}
                onClick={() => onFilesChange(files.filter((x) => x !== f))}
                className="rounded-lg p-1 text-muted focus-ring hover:text-danger"
              >
                <IconX size={16} />
              </button>
            </motion.li>
          ))}
        </AnimatePresence>
      </ul>
    </div>
  );
}
