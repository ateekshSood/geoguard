import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  Columns3,
  Mountain,
  ShieldCheck,
  Smartphone,
  Truck,
  Wifi,
  WifiOff,
} from "lucide-react";
import { api } from "./api/client";
import { AdminPanel } from "./components/AdminPanel";
import { CitizenPanel } from "./components/CitizenPanel";
import { PatternTracePanel } from "./components/PatternTracePanel";
import { RescuePanel } from "./components/RescuePanel";
import { ScenarioBar } from "./components/ScenarioBar";
import { useGeoGuardSocket } from "./hooks/useGeoGuardSocket";
import type {
  AlertItem,
  EvacuationPlan,
  PatternTrace,
  RescueOperation,
  RescueTeam,
  RiskZone,
  SecondarySlideWarning,
  SimulatorStatus,
  TelemetryUpdatePayload,
  WsEnvelope,
} from "./types/geoguard";

type PortalTab = "demo" | "admin" | "citizen" | "rescue";

function getInitialTab(): PortalTab {
  const path = window.location.pathname.replace(/^\/+/, "");
  if (path === "admin" || path === "citizen" || path === "rescue" || path === "demo") {
    return path;
  }
  return "demo";
}

export default function App() {
  const [tab, setTab] = useState<PortalTab>(getInitialTab);
  const [zones, setZones] = useState<RiskZone[]>([]);
  const [selectedZoneId, setSelectedZoneId] = useState<string>("zone-dehradun-mussoorie");
  const [scenario, setScenario] = useState<string>("escalation");
  const [intervalSec, setIntervalSec] = useState<number>(2);
  const [simStatus, setSimStatus] = useState<SimulatorStatus | null>(null);
  const [rescueOps, setRescueOps] = useState<RescueOperation[]>([]);
  const [rescueTeams, setRescueTeams] = useState<RescueTeam[]>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [latestAlert, setLatestAlert] = useState<AlertItem | null>(null);
  const [evacuationPlan, setEvacuationPlan] = useState<EvacuationPlan | null>(null);
  const [traces, setTraces] = useState<PatternTrace[]>([]);
  const [secondaryWarning, setSecondaryWarning] = useState<SecondarySlideWarning | null>(null);
  const [dbBackend, setDbBackend] = useState<string>("sqlite");
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const navigateTab = (next: PortalTab) => {
    setTab(next);
    window.history.replaceState(null, "", `/${next}`);
  };

  const showError = useCallback((msg: string) => {
    setErrorMsg(msg);
    window.setTimeout(() => {
      setErrorMsg((curr) => (curr === msg ? null : curr));
    }, 5000);
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const [health, zoneList, ops, teams, sim] = await Promise.all([
        api.health(),
        api.listZones(),
        api.listRescueOps(),
        api.listRescueTeams(),
        api.simulatorStatus(),
      ]);
      setDbBackend(health.db_backend);
      setZones(zoneList);
      setRescueOps(ops);
      setRescueTeams(teams);
      setSimStatus(sim);

      const targetId = zoneList.some((z) => z.zone_id === selectedZoneId)
        ? selectedZoneId
        : zoneList[0]?.zone_id;

      if (targetId) {
        if (targetId !== selectedZoneId) setSelectedZoneId(targetId);
        const [citView, hist] = await Promise.all([
          api.citizenView(targetId),
          api.zoneHistory(targetId, 30),
        ]);
        setLatestAlert(citView.latest_alert);
        setEvacuationPlan(citView.evacuation_plan);
        setAlerts(hist.alerts);
        setTraces(hist.pattern_traces);
      }
    } catch (err) {
      showError(`Backend unreachable: ${(err as Error).message}`);
    }
  }, [selectedZoneId, showError]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  // Connect to role-appropriate WebSocket room
  const wsPath =
    tab === "admin"
      ? "/ws/admin"
      : tab === "citizen"
        ? `/ws/citizen/${selectedZoneId}`
        : tab === "rescue"
          ? "/ws/rescue/all"
          : "/ws/demo";

  const handleWsEvent = useCallback(
    (envelope: WsEnvelope) => {
      if (envelope.event === "telemetry_update" && envelope.data) {
        const data = envelope.data as TelemetryUpdatePayload;
        setZones((prev) =>
          prev.map((z) => (z.zone_id === data.zone.zone_id ? data.zone : z))
        );
        if (data.zone.zone_id === selectedZoneId) {
          if (data.alert) {
            setLatestAlert(data.alert);
            setAlerts((prev) => [data.alert!, ...prev].slice(0, 30));
          }
          if (data.evacuation_plan) {
            setEvacuationPlan(data.evacuation_plan);
          }
          if (data.pattern_traces.length > 0) {
            setTraces((prev) => [...data.pattern_traces.slice().reverse(), ...prev].slice(0, 40));
          }
          if (!data.secondary_slide_detected && data.zone.risk_level === "SAFE") {
            setSecondaryWarning(null);
          }
        }
        if (data.rescue_operation) {
          const updatedOp = data.rescue_operation;
          setRescueOps((prev) => {
            const exists = prev.some((o) => o.operation_id === updatedOp.operation_id);
            return exists
              ? prev.map((o) => (o.operation_id === updatedOp.operation_id ? updatedOp : o))
              : [updatedOp, ...prev];
          });
        }
      } else if (
        (envelope.event === "rescue_update" || envelope.event === "evacuation_progress") &&
        envelope.data
      ) {
        const updatedOp = envelope.data as RescueOperation;
        setRescueOps((prev) => {
          const exists = prev.some((o) => o.operation_id === updatedOp.operation_id);
          return exists
            ? prev.map((o) => (o.operation_id === updatedOp.operation_id ? updatedOp : o))
            : [updatedOp, ...prev];
        });
        void api.listRescueTeams().then(setRescueTeams).catch(() => {});
        void api.listZones().then(setZones).catch(() => {});
      } else if (envelope.event === "simulator_status" && envelope.data) {
        setSimStatus(envelope.data as SimulatorStatus);
      } else if (envelope.event === "secondary_slide_warning" && envelope.data) {
        setSecondaryWarning(envelope.data as SecondarySlideWarning);
      } else if (
        envelope.event === "zone_reset" ||
        envelope.event === "zone_created" ||
        envelope.event === "zone_thresholds_updated" ||
        envelope.event === "zone_update"
      ) {
        void refreshAll();
      }
    },
    [selectedZoneId, refreshAll]
  );

  const { connected } = useGeoGuardSocket(wsPath, handleWsEvent);

  const selectedZone = zones.find((z) => z.zone_id === selectedZoneId) ?? zones[0];
  const activeRescueForZone =
    rescueOps.find(
      (o) =>
        o.zone_id === selectedZoneId &&
        o.status !== "COMPLETED" &&
        o.status !== "ABORTED"
    ) ?? null;

  const handleStartSim = async () => {
    setBusy(true);
    setSecondaryWarning(null);
    try {
      const st = await api.startSimulator({
        zone_id: selectedZoneId,
        scenario,
        interval_sec: intervalSec,
        reset_zone: true,
      });
      setSimStatus(st);
      await refreshAll();
    } catch (err) {
      showError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleStopSim = async () => {
    setBusy(true);
    try {
      setSimStatus(await api.stopSimulator());
    } catch (err) {
      showError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleStepSim = async () => {
    setBusy(true);
    try {
      const res = await api.stepSimulator(selectedZoneId, scenario);
      setSimStatus(res.simulator);
    } catch (err) {
      showError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleResetZone = async () => {
    setBusy(true);
    setSecondaryWarning(null);
    try {
      await api.stopSimulator();
      await api.resetZone(selectedZoneId);
      setTraces([]);
      await refreshAll();
    } catch (err) {
      showError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Top Navigation Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/20 text-sky-400 ring-1 ring-sky-500/40">
              <Mountain className="h-4.5 w-4.5" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-white">GeoGuard</h1>
              <p className="text-[11px] text-slate-400">
                Himalayan Landslide Early Warning &amp; Rescue Command
              </p>
            </div>
          </div>

          <nav className="flex flex-wrap items-center gap-1 rounded-xl border border-slate-800 bg-slate-900 p-1 text-xs">
            {(
              [
                { id: "demo", label: "Live Split Control Room", icon: Columns3 },
                { id: "admin", label: "Admin Portal", icon: ShieldCheck },
                { id: "citizen", label: "Citizen Portal", icon: Smartphone },
                { id: "rescue", label: "Rescue Portal", icon: Truck },
              ] as const
            ).map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                onClick={() => navigateTab(id)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium transition-colors ${
                  tab === id
                    ? "bg-sky-600 text-white"
                    : "text-slate-400 hover:bg-slate-800 hover:text-slate-100"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2 text-xs">
            <span className="rounded-md border border-slate-800 bg-slate-900 px-2 py-1 font-mono text-[11px] text-slate-400">
              DB: {dbBackend}
            </span>
            <span
              className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 font-mono text-[11px] ${
                connected
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-rose-500/40 bg-rose-500/10 text-rose-300"
              }`}
            >
              {connected ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
              {connected ? `WS ${wsPath}` : "Reconnecting..."}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1600px] space-y-4 px-4 py-4">
        {/* Error Banner */}
        {errorMsg && (
          <div className="flex items-center justify-between gap-2 rounded-xl border border-rose-500/50 bg-rose-950/50 px-4 py-2.5 text-xs text-rose-200">
            <span className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 text-rose-400" />
              {errorMsg}
            </span>
            <button
              onClick={() => setErrorMsg(null)}
              className="text-rose-300 underline hover:text-white"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Demo Scenario Switcher Bar */}
        {zones.length > 0 && (
          <ScenarioBar
            zones={zones}
            selectedZoneId={selectedZoneId}
            onSelectZone={(id) => {
              setSelectedZoneId(id);
              setSecondaryWarning(null);
            }}
            scenario={scenario}
            onSelectScenario={setScenario}
            intervalSec={intervalSec}
            onIntervalChange={setIntervalSec}
            simStatus={simStatus}
            busy={busy}
            onStart={handleStartSim}
            onStop={handleStopSim}
            onStep={handleStepSim}
            onReset={handleResetZone}
          />
        )}

        {!selectedZone ? (
          <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-400">
            <Activity className="h-4 w-4 animate-spin text-sky-400" />
            Connecting to GeoGuard backend...
          </div>
        ) : (
          <>
            {tab === "demo" && (
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
                  <div className="xl:col-span-5">
                    <AdminPanel
                      zones={zones}
                      selectedZone={selectedZone}
                      onSelectZone={setSelectedZoneId}
                      evacuationPlan={evacuationPlan}
                      alerts={alerts}
                      rescueOps={rescueOps}
                      rescueTeams={rescueTeams}
                      compact
                      onRefresh={refreshAll}
                      onError={showError}
                    />
                  </div>
                  <div className="xl:col-span-3">
                    <CitizenPanel
                      zone={selectedZone}
                      zones={zones}
                      latestAlert={latestAlert}
                      evacuationPlan={evacuationPlan}
                      activeRescue={activeRescueForZone}
                      onRefresh={refreshAll}
                      onError={showError}
                    />
                  </div>
                  <div className="xl:col-span-4">
                    <RescuePanel
                      operations={rescueOps}
                      teams={rescueTeams}
                      selectedZoneId={selectedZoneId}
                      secondarySlideWarning={secondaryWarning}
                      onRefresh={refreshAll}
                      onError={showError}
                    />
                  </div>
                </div>
                <PatternTracePanel traces={traces} />
              </div>
            )}

            {tab === "admin" && (
              <div className="space-y-4">
                <AdminPanel
                  zones={zones}
                  selectedZone={selectedZone}
                  onSelectZone={setSelectedZoneId}
                  evacuationPlan={evacuationPlan}
                  alerts={alerts}
                  rescueOps={rescueOps}
                  rescueTeams={rescueTeams}
                  onRefresh={refreshAll}
                  onError={showError}
                />
                <PatternTracePanel traces={traces} />
              </div>
            )}

            {tab === "citizen" && (
              <div className="mx-auto max-w-2xl">
                <CitizenPanel
                  zone={selectedZone}
                  zones={zones}
                  latestAlert={latestAlert}
                  evacuationPlan={evacuationPlan}
                  activeRescue={activeRescueForZone}
                  showMiniMap
                  onRefresh={refreshAll}
                  onError={showError}
                />
              </div>
            )}

            {tab === "rescue" && (
              <div className="mx-auto max-w-4xl">
                <RescuePanel
                  operations={rescueOps}
                  teams={rescueTeams}
                  secondarySlideWarning={secondaryWarning}
                  onRefresh={refreshAll}
                  onError={showError}
                />
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
