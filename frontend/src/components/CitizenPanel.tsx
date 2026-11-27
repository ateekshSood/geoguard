import { BellRing, CheckCircle, MapPin, Navigation, Smartphone } from "lucide-react";
import { api } from "../api/client";
import type { AlertItem, EvacuationPlan, RescueOperation, RiskZone } from "../types/geoguard";
import { RiskBadge } from "./RiskBadge";
import { RiskMap } from "./RiskMap";

interface CitizenPanelProps {
  zone: RiskZone;
  zones: RiskZone[];
  latestAlert: AlertItem | null;
  evacuationPlan: EvacuationPlan | null;
  activeRescue: RescueOperation | null;
  showMiniMap?: boolean;
  onRefresh: () => Promise<void>;
  onError: (msg: string) => void;
}

export function CitizenPanel({
  zone,
  zones,
  latestAlert,
  evacuationPlan,
  activeRescue,
  showMiniMap = false,
  onRefresh,
  onError,
}: CitizenPanelProps) {
  const confirmedSet = new Set(activeRescue?.evacuation_progress.confirmed_citizen_ids ?? []);

  const handleConfirm = async (citizenId: string) => {
    if (!activeRescue) return;
    try {
      await api.confirmCitizenEvacuation(activeRescue.operation_id, citizenId);
      await onRefresh();
    } catch (err) {
      onError((err as Error).message);
    }
  };

  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/50 p-4">
      {/* Header */}
      <div className="flex items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <Smartphone className="h-4 w-4 text-emerald-400" />
            <h2 className="text-sm font-bold tracking-tight text-slate-50">
              Citizen Alert &amp; Safe Route View
            </h2>
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            SMS / Push Gateway · {zone.name}
          </p>
        </div>
        <RiskBadge level={zone.risk_level} />
      </div>

      {/* Simulated SMS / Push Notification Banner */}
      {latestAlert && zone.risk_level !== "SAFE" ? (
        <div
          className={`rounded-xl border p-3.5 ${
            latestAlert.level === "CRITICAL"
              ? "border-rose-500/70 bg-rose-950/40"
              : latestAlert.level === "WARNING"
                ? "border-amber-500/60 bg-amber-950/30"
                : "border-sky-500/50 bg-sky-950/30"
          }`}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2">
              <BellRing className="h-4 w-4 shrink-0 text-rose-300" />
              <span className="text-xs font-bold text-white">{latestAlert.title}</span>
            </div>
            <span className="font-mono text-[10px] text-slate-400">
              {new Date(latestAlert.timestamp).toLocaleTimeString()}
            </span>
          </div>
          <p className="mt-1.5 text-xs text-slate-200">{latestAlert.message}</p>
          <p className="mt-2 rounded-lg bg-slate-950/70 px-2.5 py-1.5 text-xs font-semibold text-amber-200">
            {latestAlert.recommended_action}
          </p>
          <div className="mt-2 flex flex-wrap gap-1">
            {latestAlert.channels.map((ch) => (
              <span
                key={ch}
                className="rounded bg-slate-900/90 px-1.5 py-0.5 font-mono text-[10px] uppercase text-slate-300"
              >
                {ch}
              </span>
            ))}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-3.5 text-xs text-emerald-200">
          <div className="font-semibold">All Clear — Normal Slope Conditions</div>
          <p className="mt-1 text-emerald-300/80">
            Live sensors are monitoring {zone.name}. Push &amp; SMS alerts will appear here
            automatically if rainfall, moisture, or tilt crosses safety thresholds.
          </p>
        </div>
      )}

      {/* Evacuation Strategy & Nearest Shelter Route */}
      {evacuationPlan && (
        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
              <Navigation className="h-3.5 w-3.5" />
              Evacuation Plan
            </span>
            <span className="rounded bg-violet-500/20 px-2 py-0.5 font-mono text-[10px] font-semibold text-violet-300">
              {evacuationPlan.strategy_name}
            </span>
          </div>

          {evacuationPlan.target_shelter && (
            <div className="mt-2 flex items-start gap-2 rounded-lg border border-emerald-500/30 bg-emerald-950/20 p-2.5 text-xs">
              <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
              <div>
                <div className="font-semibold text-emerald-200">
                  {evacuationPlan.target_shelter.name}
                </div>
                <div className="text-[11px] text-emerald-300/80">
                  {evacuationPlan.distance_km > 0
                    ? `${evacuationPlan.distance_km} km safe route · `
                    : ""}
                  Capacity: {evacuationPlan.target_shelter.capacity} people
                </div>
              </div>
            </div>
          )}

          <ul className="mt-2 space-y-1 text-[11px] text-slate-300">
            {evacuationPlan.instructions.map((step, i) => (
              <li key={i} className="flex items-start gap-1.5">
                <span className="font-mono text-slate-500">{i + 1}.</span>
                <span>{step}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {showMiniMap && (
        <RiskMap
          zones={zones}
          selectedZoneId={zone.zone_id}
          evacuationPlan={evacuationPlan}
          heightClass="h-56"
        />
      )}

      {/* Citizen Fork Track: Confirm Evacuation */}
      <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
        <div className="mb-2 flex items-center justify-between text-xs">
          <span className="font-semibold text-slate-200">
            Registered Citizens — Confirm Evacuation
          </span>
          {activeRescue && (
            <span className="font-mono text-[11px] text-emerald-400">
              {activeRescue.evacuation_progress.confirmed_count}/
              {activeRescue.evacuation_progress.total_citizens} Safe
            </span>
          )}
        </div>

        <div className="space-y-1.5">
          {zone.citizens.map((cit) => {
            const confirmed = confirmedSet.has(cit.citizen_id);
            return (
              <div
                key={cit.citizen_id}
                className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/70 px-2.5 py-2 text-xs"
              >
                <div>
                  <div className="font-medium text-slate-100">{cit.name}</div>
                  <div className="font-mono text-[10px] text-slate-400">{cit.phone}</div>
                </div>

                {activeRescue ? (
                  confirmed ? (
                    <span className="inline-flex items-center gap-1 rounded-md bg-emerald-500/20 px-2.5 py-1 text-[11px] font-semibold text-emerald-300">
                      <CheckCircle className="h-3.5 w-3.5" />
                      Evacuated
                    </span>
                  ) : (
                    <button
                      onClick={() => handleConfirm(cit.citizen_id)}
                      className="rounded-md bg-emerald-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-500"
                    >
                      Confirm Evacuated
                    </button>
                  )
                ) : (
                  <span className="text-[11px] text-slate-500">Standby</span>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
