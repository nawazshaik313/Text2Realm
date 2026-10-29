"use client";

import { motion } from "framer-motion";
import Link from "next/link";

import { cn } from "@/lib/cn";

import { IconSpinner } from "./icons";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

type Common = {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: React.ReactNode;
  fullWidth?: boolean;
  className?: string;
  children?: React.ReactNode;
};

type ButtonProps = Common &
  Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "onDrag" | "onDragStart" | "onDragEnd" | "onAnimationStart"> & {
    href?: undefined;
  };
type LinkProps = Common & { href: string; "aria-label"?: string; prefetch?: boolean };

const VARIANT: Record<Variant, string> = {
  primary:
    "bg-accent text-accent-fg hover:bg-accent-hover shadow-[0_8px_24px_-8px_var(--accent)] border border-white/20",
  secondary: "glass text-fg hover:bg-[var(--glass-strong)]",
  ghost: "text-fg hover:bg-[var(--glass)] border border-transparent",
  danger: "bg-danger text-white hover:opacity-90 border border-white/10",
};
const SIZE: Record<Size, string> = {
  sm: "h-8 px-3 text-sm gap-1.5 rounded-xl",
  md: "h-10 px-4 text-sm gap-2 rounded-2xl",
  lg: "h-12 px-6 text-base gap-2 rounded-2xl",
};

function classes({ variant = "primary", size = "md", fullWidth, className }: Common) {
  return cn(
    "focus-ring inline-flex select-none items-center justify-center font-medium transition-colors",
    "disabled:cursor-not-allowed disabled:opacity-50 aria-disabled:opacity-50",
    VARIANT[variant],
    SIZE[size],
    fullWidth && "w-full",
    className,
  );
}

export function GlassButton(props: ButtonProps | LinkProps) {
  const { loading, icon, children } = props;
  const content = (
    <>
      {loading ? <IconSpinner size={16} /> : icon}
      {children}
    </>
  );
  if (props.href !== undefined) {
    const { href, prefetch } = props as LinkProps;
    if (/^https?:\/\//.test(href)) {
      // another server (the API's Google sign-in): a normal link, it must leave the Next.js app
      return (
        <a href={href} className={classes(props)} aria-label={props["aria-label"]}>
          {content}
        </a>
      );
    }
    return (
      <Link href={href} prefetch={prefetch} className={classes(props)} aria-label={props["aria-label"]}>
        {content}
      </Link>
    );
  }
  const { variant, size, fullWidth, className, loading: _l, icon: _i, disabled, type, ...rest } = props as ButtonProps;
  void _l;
  void _i;
  return (
    <motion.button
      type={type ?? "button"}
      whileTap={disabled || loading ? undefined : { scale: 0.97 }}
      className={classes({ variant, size, fullWidth, className })}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {content}
    </motion.button>
  );
}
