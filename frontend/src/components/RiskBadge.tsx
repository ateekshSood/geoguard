import type { RescueStatus, RiskLevel } from "../types/geoguard";

const RISK_STYLES: Record<RiskLevel, string> = {
  SAFE: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  WATCH: "bg-sky-500/15 text-sky-300 border-sky-500/40",
  WARNING: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  CRITICAL: "bg-rose-600/20 text-rose-300 border-rose-500/60 animate-pulse",
};

const RESCUE_STYLES: Record<RescueStatus, string> = {
  CREATED: "bg-slate-700/60 text-slate-200 border-slate-500/50",
  ASSIGNED: "bg-sky-500/15 text-sky-300 border-sky-500/40",
  EN_ROUTE: "bg-indigo-500/15 text-indigo-300 border-indigo-500/40",
  ACTIVE_RESCUE: "bg-amber-500/20 text-amber-300 border-amber-500/50 animate-pulse",
  COMPLETED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  ABORTED: "bg-rose-600/20 text-rose-300 border-rose-500/60",
};

export function RiskBadge({
  level,
  size = "md",
}: {
  level: RiskLevel;
  size?: "sm" | "md";
}) {
  const pad = size === "sm" ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-1 text-xs";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-semibold tracking-wide ${pad} ${RISK_STYLES[level]}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {level}
    </span>
  );
}

export function RescueBadge({ status }: { status: RescueStatus }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${RESCUE_STYLES[status]}`}
    >
      {status.replace("_", " ")}
    </span>
  );
}
