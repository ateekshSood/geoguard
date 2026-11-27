import { useState } from "react";
import { AlertTriangle, CheckCircle2, Radio, Truck, XOctagon } from "lucide-react";
import { api } from "../api/client";
import type {
  RescueOperation,
  RescueTeam,
  SecondarySlideWarning,
} from "../types/geoguard";
import { RescueBadge } from "./RiskBadge";

interface RescuePanelProps {
  operations: RescueOperation[];
  teams: RescueTeam[];
  selectedZoneId?: string;
  secondarySlideWarning: SecondarySlideWarning | null;
  onRefresh: () => Promise<void>;
  onError: (msg: string) => void;
}

export function RescuePanel({
  operations,
  teams,
  selectedZoneId,
  secondarySlideWarning,
  onRefresh,
  onError,
}: RescuePanelProps) {
  const [teamFilter, setTeamFilter] = useState<string>("all");
  const [assignChoice, setAssignChoice] = useState<Record<string, string>>({});
  const [overrideFork, setOverrideFork] = useState<boolean>(false);
  const [busyId, setBusyId] = useState<string | null>(null);

  const filteredOps = operations.filter((op) => {
    if (selectedZoneId && op.zone_id !== selectedZoneId) return false;
    if (teamFilter !== "all" && op.assigned_team_id !== teamFilter) return false;
    return true;
  });

  const runAction = async (
    opId: string,
    fn: () => Promise<unknown>
  ) => {
    setBusyId(opId);
    try {
      await fn();
      await onRefresh();
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/50 p-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <Truck className="h-4 w-4 text-amber-400" />
            <h2 className="text-sm font-bold tracking-tight text-slate-50">
              Rescue Team Dispatch Console
            </h2>
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            FSM: Created → Assigned → EnRoute → ActiveRescue → Completed / Aborted
          </p>
        </div>

        <select
          value={teamFilter}
          onChange={(e) => setTeamFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-100"
        >
          <option value="all">All Rescue Units</option>
          {teams.map((t) => (
            <option key={t.team_id} value={t.team_id}>
              {t.name} ({t.status})
            </option>
          ))}
        </select>
      </div>

      {/* Severe Secondary Slide Flash Warning */}
      {secondarySlideWarning &&
        (!selectedZoneId || secondarySlideWarning.zone_id === selectedZoneId) && (
          <div className="flex items-start gap-2.5 rounded-xl border border-rose-500 bg-rose-950/60 p-3 text-xs text-rose-200 animate-pulse">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
            <div>
              <div className="font-bold text-rose-100">
                SEVERE SECONDARY LANDSLIDE DETECTED ({secondarySlideWarning.slope_tilt_deg}°)
              </div>
              <p className="mt-0.5 text-rose-200/90">
                Slope angle exceeded abort threshold ({secondarySlideWarning.threshold_deg}°).
                Pull rescue personnel out via <strong>Abort (Secondary Slide)</strong>.
              </p>
            </div>
          </div>
        )}

      {/* Team Status Strip */}
      <div className="flex flex-wrap gap-2">
        {teams.map((t) => (
          <div
            key={t.team_id}
            className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-1 text-[11px]"
          >
            <Radio
              className={`h-3 w-3 ${
                t.status === "AVAILABLE" ? "text-emerald-400" : "text-amber-400"
              }`}
            />
            <span className="font-medium text-slate-200">{t.name}</span>
            <span className="font-mono text-[10px] text-slate-400">({t.status})</span>
          </div>
        ))}
      </div>

      {/* Operations List */}
      {filteredOps.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/40 p-6 text-center text-xs text-slate-500">
          No rescue missions dispatched yet. When a zone enters <strong>CRITICAL</strong>, the
          mission appears here live with step-by-step state controls.
        </div>
      ) : (
        <div className="space-y-3">
          {filteredOps.slice(0, 4).map((op) => {
            const prog = op.evacuation_progress;
            const pct =
              prog.total_citizens > 0
                ? Math.round((prog.confirmed_count / prog.total_citizens) * 100)
                : 100;
            const disabled = busyId === op.operation_id;

            return (
              <div
                key={op.operation_id}
                className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-slate-100">
                        {op.operation_id}
                      </span>
                      <RescueBadge status={op.status} />
                    </div>
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      Zone: <span className="text-slate-200">{op.zone_id}</span> · Unit:{" "}
                      <span className="text-slate-200">
                        {op.assigned_team_id ?? "Awaiting Assignment"}
                      </span>
                    </p>
                  </div>
                  {op.evacuation_plan?.target_shelter && (
                    <span className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] text-emerald-300">
                      Shelter: {op.evacuation_plan.target_shelter.name}
                    </span>
                  )}
                </div>

                {/* Fork / Join Citizen Progress Bar */}
                <div className="mt-3">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-400">
                      Fork/Join — Citizen Evacuation Confirmations
                    </span>
                    <span className="font-mono font-semibold text-emerald-300">
                      {prog.confirmed_count}/{prog.total_citizens} ({pct}%)
                    </span>
                  </div>
                  <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full rounded-full bg-emerald-500 transition-all duration-300"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>

                {/* Legal State Machine Action Controls */}
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  {op.status === "CREATED" && (
                    <>
                      <select
                        value={assignChoice[op.operation_id] || teams[0]?.team_id || ""}
                        onChange={(e) =>
                          setAssignChoice((prev) => ({
                            ...prev,
                            [op.operation_id]: e.target.value,
                          }))
                        }
                        className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100"
                      >
                        {teams.map((t) => (
                          <option key={t.team_id} value={t.team_id}>
                            {t.name}
                          </option>
                        ))}
                      </select>
                      <button
                        disabled={disabled}
                        onClick={() =>
                          runAction(op.operation_id, () =>
                            api.assignRescueTeam(
                              op.operation_id,
                              assignChoice[op.operation_id] || teams[0]?.team_id || ""
                            )
                          )
                        }
                        className="rounded-lg bg-sky-600 px-3 py-1.5 font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
                      >
                        1. assignTeam() → ASSIGNED
                      </button>
                    </>
                  )}

                  {op.status === "ASSIGNED" && (
                    <button
                      disabled={disabled}
                      onClick={() =>
                        runAction(op.operation_id, () =>
                          api.transitionRescue(op.operation_id, "team_departed")
                        )
                      }
                      className="rounded-lg bg-indigo-600 px-3 py-1.5 font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
                    >
                      2. teamDeparted() → EN_ROUTE
                    </button>
                  )}

                  {op.status === "EN_ROUTE" && (
                    <button
                      disabled={disabled}
                      onClick={() =>
                        runAction(op.operation_id, () =>
                          api.transitionRescue(op.operation_id, "arrived_at_zone")
                        )
                      }
                      className="rounded-lg bg-amber-600 px-3 py-1.5 font-semibold text-white hover:bg-amber-500 disabled:opacity-50"
                    >
                      3. arrivedAtZone() → ACTIVE_RESCUE
                    </button>
                  )}

                  {op.status === "ACTIVE_RESCUE" && (
                    <div className="flex w-full flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          disabled={disabled}
                          onClick={() =>
                            runAction(op.operation_id, () =>
                              api.transitionRescue(op.operation_id, "all_citizens_evacuated", {
                                on_site_override: overrideFork,
                              })
                            )
                          }
                          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          4. allCitizensEvacuated() → COMPLETED
                        </button>
                        {!prog.is_all_confirmed && (
                          <label className="flex items-center gap-1 text-[11px] text-slate-400">
                            <input
                              type="checkbox"
                              checked={overrideFork}
                              onChange={(e) => setOverrideFork(e.target.checked)}
                              className="accent-emerald-500"
                            />
                            On-site override
                          </label>
                        )}
                      </div>

                      <button
                        disabled={disabled}
                        onClick={() =>
                          runAction(op.operation_id, () =>
                            api.transitionRescue(op.operation_id, "abort_secondary_slide", {
                              abort_reason: secondarySlideWarning
                                ? `Severe secondary slide (${secondarySlideWarning.slope_tilt_deg}°)`
                                : "Severe secondary slide detected on-site",
                            })
                          )
                        }
                        className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-3 py-1.5 font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
                      >
                        <XOctagon className="h-3.5 w-3.5" />
                        Abort [severeSecondarySlide]
                      </button>
                    </div>
                  )}
                </div>

                {/* Completion / Abort Metrics */}
                {op.metrics && (
                  <div className="mt-3 rounded-lg border border-slate-800 bg-slate-900/90 px-2.5 py-2 font-mono text-[11px] text-slate-300">
                    Outcome: <strong>{String(op.metrics.outcome)}</strong> · Duration:{" "}
                    {String(op.metrics.duration_seconds)}s · Citizens:{" "}
                    {String(op.metrics.citizens_confirmed)}/{String(op.metrics.total_citizens)}
                    {op.abort_reason ? ` · Reason: ${op.abort_reason}` : ""}
                  </div>
                )}

                {/* Compact Status Log */}
                {op.status_log.length > 0 && (
                  <div className="mt-2.5 border-t border-slate-800/80 pt-2 text-[11px] text-slate-400">
                    {op.status_log.slice(-3).map((entry, idx) => (
                      <div key={idx} className="flex items-center justify-between gap-2">
                        <span className="truncate">
                          <span className="font-mono text-slate-300">{entry.to}</span> —{" "}
                          {entry.note}
                        </span>
                        <span className="shrink-0 font-mono text-[10px] text-slate-500">
                          {new Date(entry.timestamp).toLocaleTimeString()}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
