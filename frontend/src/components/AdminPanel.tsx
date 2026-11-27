import { useEffect, useState } from "react";
import { CheckCircle2, Plus, ShieldCheck, Sliders, Users } from "lucide-react";
import { api } from "../api/client";
import type {
  AlertItem,
  EvacuationPlan,
  RescueOperation,
  RescueTeam,
  RiskZone,
} from "../types/geoguard";
import { RescueBadge, RiskBadge } from "./RiskBadge";
import { RiskMap } from "./RiskMap";
import { SensorGauges } from "./SensorGauges";

interface AdminPanelProps {
  zones: RiskZone[];
  selectedZone: RiskZone;
  onSelectZone: (zoneId: string) => void;
  evacuationPlan: EvacuationPlan | null;
  alerts: AlertItem[];
  rescueOps: RescueOperation[];
  rescueTeams: RescueTeam[];
  compact?: boolean;
  onRefresh: () => Promise<void>;
  onError: (msg: string) => void;
}

export function AdminPanel({
  zones,
  selectedZone,
  onSelectZone,
  evacuationPlan,
  alerts,
  rescueOps,
  rescueTeams,
  compact = false,
  onRefresh,
  onError,
}: AdminPanelProps) {
  const [rainWatch, setRainWatch] = useState(selectedZone.thresholds.rainfall_watch);
  const [soilWarn, setSoilWarn] = useState(selectedZone.thresholds.soil_moisture_warning);
  const [tiltCrit, setTiltCrit] = useState(selectedZone.thresholds.slope_tilt_critical);
  const [tiltAbort, setTiltAbort] = useState(selectedZone.thresholds.secondary_slide_abort);
  const [showCreate, setShowCreate] = useState(false);
  const [newZoneId, setNewZoneId] = useState("");
  const [newZoneName, setNewZoneName] = useState("");
  const [newLat, setNewLat] = useState("30.3165");
  const [newLon, setNewLon] = useState("78.0322");
  const [saving, setSaving] = useState(false);
  const [selectedTeams, setSelectedTeams] = useState<Record<string, string>>({});

  useEffect(() => {
    setRainWatch(selectedZone.thresholds.rainfall_watch);
    setSoilWarn(selectedZone.thresholds.soil_moisture_warning);
    setTiltCrit(selectedZone.thresholds.slope_tilt_critical);
    setTiltAbort(selectedZone.thresholds.secondary_slide_abort);
  }, [selectedZone.zone_id, selectedZone.thresholds]);

  const zoneOps = rescueOps.filter((o) => o.zone_id === selectedZone.zone_id);

  const handleSaveThresholds = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.patchThresholds(selectedZone.zone_id, {
        rainfall_watch: rainWatch,
        soil_moisture_warning: soilWarn,
        slope_tilt_critical: tiltCrit,
        secondary_slide_abort: tiltAbort,
      });
      await onRefresh();
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleCreateZone = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const created = await api.createZone({
        zone_id: newZoneId.trim().toLowerCase().replace(/\s+/g, "-"),
        name: newZoneName.trim(),
        region: "Uttarakhand, India",
        lat: Number(newLat),
        lon: Number(newLon),
      });
      setShowCreate(false);
      setNewZoneId("");
      setNewZoneName("");
      await onRefresh();
      onSelectZone(created.zone_id);
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleAllClear = async () => {
    try {
      await api.grantAllClear(selectedZone.zone_id);
      await onRefresh();
    } catch (err) {
      onError((err as Error).message);
    }
  };

  const handleAssign = async (opId: string) => {
    const teamId = selectedTeams[opId] || rescueTeams[0]?.team_id;
    if (!teamId) return;
    try {
      await api.assignRescueTeam(opId, teamId);
      await onRefresh();
    } catch (err) {
      onError((err as Error).message);
    }
  };

  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/50 p-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-sky-400" />
            <h2 className="text-sm font-bold tracking-tight text-slate-50">
              Admin Operations Dashboard
            </h2>
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            {selectedZone.name} · {selectedZone.region} ({selectedZone.current_state})
          </p>
        </div>

        <div className="flex items-center gap-2">
          <RiskBadge level={selectedZone.risk_level} />
          {selectedZone.risk_level === "CRITICAL" && (
            <button
              onClick={handleAllClear}
              disabled={selectedZone.active_rescue_in_progress}
              className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-40"
              title={
                selectedZone.active_rescue_in_progress
                  ? "Finish or abort active rescue before granting All Clear"
                  : "Grant All Clear (Critical -> Safe once sensors stabilize)"
              }
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Grant All Clear
            </button>
          )}
        </div>
      </div>

      {/* Live Telemetry Gauges */}
      <SensorGauges zone={selectedZone} />

      {/* Leaflet Geospatial Map */}
      <RiskMap
        zones={zones}
        selectedZoneId={selectedZone.zone_id}
        onSelectZone={onSelectZone}
        evacuationPlan={evacuationPlan}
        heightClass={compact ? "h-52" : "h-72"}
      />

      {/* Threshold Management + Zone Creation */}
      <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
        <div className="mb-2 flex items-center justify-between">
          <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-300">
            <Sliders className="h-3.5 w-3.5 text-sky-400" />
            Zone Thresholds
          </span>
          <button
            type="button"
            onClick={() => setShowCreate((v) => !v)}
            className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2 py-0.5 text-[11px] text-slate-300 hover:border-sky-500 hover:text-white"
          >
            <Plus className="h-3 w-3" />
            New Zone
          </button>
        </div>

        {showCreate ? (
          <form onSubmit={handleCreateZone} className="grid grid-cols-2 gap-2 text-xs">
            <input
              required
              placeholder="zone-id (e.g. zone-tehri)"
              value={newZoneId}
              onChange={(e) => setNewZoneId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-100"
            />
            <input
              required
              placeholder="Zone Name"
              value={newZoneName}
              onChange={(e) => setNewZoneName(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-100"
            />
            <input
              required
              type="number"
              step="0.0001"
              placeholder="Latitude"
              value={newLat}
              onChange={(e) => setNewLat(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-100"
            />
            <input
              required
              type="number"
              step="0.0001"
              placeholder="Longitude"
              value={newLon}
              onChange={(e) => setNewLon(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-100"
            />
            <button
              type="submit"
              disabled={saving}
              className="col-span-2 rounded-lg bg-sky-600 py-1.5 font-semibold text-white hover:bg-sky-500"
            >
              Create Risk Zone
            </button>
          </form>
        ) : (
          <form onSubmit={handleSaveThresholds} className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-5">
            <label className="flex flex-col gap-1 text-[11px] text-slate-400">
              Rain Watch
              <input
                type="number"
                value={rainWatch}
                onChange={(e) => setRainWatch(Number(e.target.value))}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-[11px] text-slate-400">
              Soil Warn %
              <input
                type="number"
                value={soilWarn}
                onChange={(e) => setSoilWarn(Number(e.target.value))}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-[11px] text-slate-400">
              Tilt Crit °
              <input
                type="number"
                value={tiltCrit}
                onChange={(e) => setTiltCrit(Number(e.target.value))}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-[11px] text-slate-400">
              Abort Tilt °
              <input
                type="number"
                value={tiltAbort}
                onChange={(e) => setTiltAbort(Number(e.target.value))}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-slate-100"
              />
            </label>
            <button
              type="submit"
              disabled={saving}
              className="self-end rounded-lg border border-sky-500/40 bg-sky-500/15 py-1.5 font-semibold text-sky-300 hover:bg-sky-500/25"
            >
              Save
            </button>
          </form>
        )}
      </div>

      {/* Active Rescue Operations Assignment */}
      <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
        <div className="mb-2 flex items-center justify-between text-xs">
          <span className="flex items-center gap-1.5 font-semibold text-slate-300">
            <Users className="h-3.5 w-3.5 text-amber-400" />
            Rescue Operations ({zoneOps.length})
          </span>
        </div>
        {zoneOps.length === 0 ? (
          <p className="text-xs text-slate-500">
            No rescue operations triggered yet. Escalate to CRITICAL to auto-dispatch.
          </p>
        ) : (
          <div className="space-y-2">
            {zoneOps.slice(0, 3).map((op) => (
              <div
                key={op.operation_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/70 p-2 text-xs"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-semibold text-slate-200">
                      {op.operation_id}
                    </span>
                    <RescueBadge status={op.status} />
                  </div>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Evacuated: {op.evacuation_progress.confirmed_count}/
                    {op.evacuation_progress.total_citizens} · Team:{" "}
                    {op.assigned_team_id ?? "Unassigned"}
                  </p>
                </div>

                {op.status === "CREATED" && (
                  <div className="flex items-center gap-1.5">
                    <select
                      value={selectedTeams[op.operation_id] || rescueTeams[0]?.team_id || ""}
                      onChange={(e) =>
                        setSelectedTeams((prev) => ({
                          ...prev,
                          [op.operation_id]: e.target.value,
                        }))
                      }
                      className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-100"
                    >
                      {rescueTeams.map((t) => (
                        <option key={t.team_id} value={t.team_id}>
                          {t.name} ({t.status})
                        </option>
                      ))}
                    </select>
                    <button
                      onClick={() => handleAssign(op.operation_id)}
                      className="rounded bg-amber-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-amber-500"
                    >
                      Assign
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Advisory & Alert Log */}
      {!compact && (
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
            Recent Advisory &amp; Alert Logs
          </h3>
          {alerts.length === 0 ? (
            <p className="text-xs text-slate-500">No alerts recorded for this zone yet.</p>
          ) : (
            <div className="max-h-40 space-y-1.5 overflow-y-auto">
              {alerts.slice(0, 10).map((al) => (
                <div
                  key={al.alert_id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/70 px-2.5 py-1.5 text-xs"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <RiskBadge level={al.level} size="sm" />
                      <span className="truncate font-medium text-slate-200">{al.title}</span>
                    </div>
                    <p className="mt-0.5 truncate text-[11px] text-slate-400">{al.message}</p>
                  </div>
                  <span className="shrink-0 font-mono text-[10px] text-slate-500">
                    {new Date(al.timestamp).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
