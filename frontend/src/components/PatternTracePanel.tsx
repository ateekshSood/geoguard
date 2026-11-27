import { Sparkles } from "lucide-react";
import type { PatternTrace } from "../types/geoguard";

const PATTERN_COLORS: Record<string, string> = {
  State: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  Factory: "bg-sky-500/20 text-sky-300 border-sky-500/40",
  Strategy: "bg-violet-500/20 text-violet-300 border-violet-500/40",
  Observer: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
};

export function PatternTracePanel({ traces }: { traces: PatternTrace[] }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
      <div className="mb-2 flex items-center justify-between">
        <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
          <Sparkles className="h-3.5 w-3.5 text-violet-400" />
          Live GoF Design Pattern Trace
        </h3>
        <span className="font-mono text-[11px] text-slate-500">
          {traces.length} events
        </span>
      </div>
      {traces.length === 0 ? (
        <p className="py-3 text-center text-xs text-slate-500">
          Start a scenario replay or click &ldquo;Step 1 Row&rdquo; to watch State, Factory,
          Strategy, and Observer patterns fire live.
        </p>
      ) : (
        <div className="max-h-44 space-y-1.5 overflow-y-auto pr-1">
          {traces.slice(0, 20).map((tr, idx) => (
            <div
              key={`${tr.timestamp}-${idx}`}
              className="flex items-start gap-2 rounded-lg border border-slate-800/80 bg-slate-950/70 px-2.5 py-1.5 text-xs"
            >
              <span
                className={`mt-0.5 shrink-0 rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                  PATTERN_COLORS[tr.pattern] ?? "bg-slate-800 text-slate-300 border-slate-700"
                }`}
              >
                {tr.pattern}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-mono text-[11px] font-semibold text-slate-200">
                    {tr.component} → {tr.action}
                  </span>
                  <span className="shrink-0 font-mono text-[10px] text-slate-500">
                    {new Date(tr.timestamp).toLocaleTimeString()}
                  </span>
                </div>
                <p className="truncate text-[11px] text-slate-400">{tr.details}</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
