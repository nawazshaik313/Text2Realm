import { cn } from "@/lib/cn";

import { GlassCard } from "./GlassCard";

type Props = {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
  className?: string;
};

export function EmptyState({ icon, title, description, action, className }: Props) {
  return (
    <GlassCard variant="subtle" padding="lg" className={cn("flex flex-col items-center gap-3 text-center", className)}>
      {icon && (
        <span className="flex size-14 items-center justify-center rounded-3xl bg-accent-soft text-accent">{icon}</span>
      )}
      <h3 className="text-lg font-semibold">{title}</h3>
      {description && <p className="max-w-md text-sm text-muted">{description}</p>}
      {action && <div className="pt-2">{action}</div>}
    </GlassCard>
  );
}
