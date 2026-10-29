import { IconAlert, IconCheck, IconInfo } from "@/components/ui";
import { cn } from "@/lib/cn";

const STYLE = {
  error: ["bg-danger-soft text-danger", IconAlert],
  success: ["bg-success-soft text-success", IconCheck],
  info: ["bg-info-soft text-info", IconInfo],
} as const;

/** A message box above a form. role=alert so screen readers announce it. */
export function Alert({
  tone = "error",
  children,
  className,
}: {
  tone?: keyof typeof STYLE;
  children: React.ReactNode;
  className?: string;
}) {
  const [style, Icon] = STYLE[tone];
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn("flex items-start gap-2 rounded-2xl px-4 py-3 text-sm", style, className)}
    >
      <Icon size={18} className="mt-0.5 shrink-0" />
      <div>{children}</div>
    </div>
  );
}
