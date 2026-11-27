import { Play, RotateCcw, SkipForward, Square } from "lucide-react";
import type { RiskZone, SimulatorStatus } from "../types/geoguard";

interface ScenarioBarProps {
  zones: RiskZone[];
  selectedZoneId: string;
  onSelectZone: (zoneId: string) => void;
  scenario: string;
  onSelectScenario: (scenario: string) => void;
  intervalSec: number;
  onIntervalChange: (val: number) => void;
  simStatus: SimulatorStatus | null;
  busy: boolean;
  onStart: () => void;
  onStop: () => void;
  onStep: () => void;
  onReset: () => void;
}

export function ScenarioBar({
  zones,
  selectedZoneId,
  onSelectZone,
  scenario,
  onSelectScenario,
  intervalSec,
  onIntervalChange,
  simStatus,
  busy,
  onStart,
  onStop,
  onStep,
  onReset,
}: ScenarioBarProps) {
  const scenarios = simStatus?.available_scenarios ?? [
    { name: "normal", filename: "scenario_normal.csv", rows: 12 },
    { name: "escalation", filename: "scenario_escalation.csv", rows: 15 },
    { name: "secondary_slide", filename: "scenario_secondary_slide.csv", rows: 8 },
  ];

  const running = simStatus?.running ?? false;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/90 px-4 py-2.5">
      <div className="flex flex-wrap items-center gap-2.5 text-xs">
        <span className="font-semibold uppercase tracking-wider text-slate-400">
          Edge Simulator
        </span>

        <select
          value={selectedZoneId}
          onChange={(e) => onSelectZone(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
        >
          {zones.map((z) => (
            <option key={z.zone_id} value={z.zone_id}>
              {z.name} ({z.risk_level})
            </option>
          ))}
        </select>

        <select
          value={scenario}
          onChange={(e) => onSelectScenario(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
        >
          {scenarios.map((sc) => (
            <option key={sc.name} value={sc.name}>
              {sc.name === "normal"
                ? "Normal Replay"
                : sc.name === "escalation"
                  ? "Escalation Replay (Safe→Critical)"
                  : sc.name === "secondary_slide"
                    ? "Secondary Slide Abort"
                    : sc.name}{" "}
              ({sc.rows} rows)
            </option>
          ))}
        </select>

        <label className="flex items-center gap-1.5 text-slate-400">
          <span>Tick</span>
          <select
            value={intervalSec}
            onChange={(e) => onIntervalChange(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-100"
          >
            <option value={1}>1s</option>
            <option value={2}>2s</option>
            <option value={3}>3s</option>
          </select>
        </label>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {simStatus && simStatus.total_rows > 0 && (
          <span className="rounded-md border border-slate-800 bg-slate-950 px-2.5 py-1 font-mono text-[11px] text-slate-300">
            Row {simStatus.row_index}/{simStatus.total_rows}
            {running ? " · STREAMING" : ""}
          </span>
        )}

        {!running ? (
          <button
            onClick={onStart}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            Start Replay
          </button>
        ) : (
          <button
            onClick={onStop}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
          >
            <Square className="h-3.5 w-3.5" />
            Stop
          </button>
        )}

        <button
          onClick={onStep}
          disabled={busy || running}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-100 hover:bg-slate-700 disabled:opacity-40"
          title="Emit exactly 1 CSV row for slide-by-slide walkthrough"
        >
          <SkipForward className="h-3.5 w-3.5" />
          Step 1 Row
        </button>

        <button
          onClick={onReset}
          disabled={busy}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs font-medium text-slate-300 hover:border-slate-500 hover:text-white disabled:opacity-40"
          title="Reset selected zone to SafeState for a clean demo run"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Reset
        </button>
      </div>
    </div>
  );
}
