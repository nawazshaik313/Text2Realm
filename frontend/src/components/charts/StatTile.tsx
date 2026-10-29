import { GlassCard } from "@/components/ui";

export function StatTile({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <GlassCard className="flex flex-col gap-1">
      <p className="text-sm text-muted">{label}</p>
      <p className="text-3xl font-semibold tracking-tight tabular-nums">{value}</p>
      {sub && <p className="text-xs text-muted">{sub}</p>}
    </GlassCard>
  );
}
