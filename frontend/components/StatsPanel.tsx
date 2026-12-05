import type { SystemStats } from "@/types";

interface Props {
  stats: SystemStats;
}

function Meter({ label, pct, detail }: { label: string; pct: number; detail: string }) {
  const clamped = Math.min(100, Math.max(0, pct));
  const color = clamped >= 90 ? "bg-red-500" : clamped >= 70 ? "bg-amber-500" : "bg-blue-500";

  return (
    <div>
      <div className="flex items-center justify-between text-xs text-gray-600">
        <span>{label}</span>
        <span className="font-mono">{clamped.toFixed(0)}%</span>
      </div>
      <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-gray-100">
        <div
          className={`h-full rounded-full transition-all duration-500 ${color}`}
          style={{ width: `${clamped}%` }}
        />
      </div>
      <p className="mt-0.5 text-[11px] text-gray-400">{detail}</p>
    </div>
  );
}

export function StatsPanel({ stats }: Props) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      <Meter
        label="CPU (system)"
        pct={stats.cpu_percent}
        detail={`readerike process: ${stats.process_cpu_percent.toFixed(0)}%`}
      />
      <Meter
        label="RAM (system)"
        pct={stats.ram_percent}
        detail={`${(stats.ram_used_mb / 1024).toFixed(1)} / ${(stats.ram_total_mb / 1024).toFixed(1)} GB · process: ${(stats.process_ram_mb / 1024).toFixed(2)} GB`}
      />
    </div>
  );
}
