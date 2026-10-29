import { cn } from "@/lib/cn";

type Props = React.HTMLAttributes<HTMLDivElement> & {
  variant?: "default" | "strong" | "subtle";
  padding?: "none" | "sm" | "md" | "lg";
  /** Lifts slightly on hover; use for clickable cards. */
  interactive?: boolean;
};

const PADDING = { none: "", sm: "p-3", md: "p-5", lg: "p-7" };
const VARIANT = { default: "glass", strong: "glass-strong", subtle: "glass-subtle" };

export function GlassCard({ variant = "default", padding = "md", interactive, className, children, ...rest }: Props) {
  return (
    <div
      className={cn(
        VARIANT[variant],
        "rounded-glass",
        PADDING[padding],
        interactive && "transition duration-200 ease-out hover:-translate-y-0.5 hover:shadow-xl",
        className,
      )}
      {...rest}
    >
      {children}
    </div>
  );
}
