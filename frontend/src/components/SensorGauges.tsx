import { CloudRain, Droplets, Gauge, Mountain } from "lucide-react";
import type { RiskZone } from "../types/geoguard";

interface GaugeProps {
  label: string;
  value: number;
  unit: string;
  max: number;
  threshold: number;
  icon: React.ReactNode;
  accentClass: string;
}

function MeterCard({ label, value, unit, max, threshold, icon, accentClass }: GaugeProps) {
  const pct = Math.min(100, Math.max(0, (value / max) * 100));
  const threshPct = Math.min(100, Math.max(0, (threshold / max) * 100));
  const breached = value > threshold;

  return (
    <div
      className={`rounded-xl border p-3 transition-colors ${
        breached
          ? "border-rose-500/60 bg-rose-950/20"
          : "border-slate-800 bg-slate-900/70"
      }`}
    >
      <div className="flex items-center justify-between text-xs text-slate-400">
        <span className="flex items-center gap-1.5 font-medium text-slate-300">
          {icon}
          {label}
        </span>
        <span className="font-mono text-[11px] text-slate-400">
          limit {threshold}
          {unit}
        </span>
      </div>
      <div className="mt-1.5 flex items-baseline justify-between">
        <span className="font-mono text-2xl font-bold tabular-nums text-slate-50">
          {value.toFixed(1)}
          <span className="ml-1 text-xs font-normal text-slate-400">{unit}</span>
        </span>
        {breached && (
          <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-rose-300">
            BREACH
          </span>
        )}
      </div>
      <div className="relative mt-2.5 h-2 w-full overflow-hidden rounded-full bg-slate-800">
        <div
          className={`h-full rounded-full transition-all duration-300 ${
            breached ? "bg-rose-500" : accentClass
          }`}
          style={{ width: `${pct}%` }}
        />
        <div
          className="absolute top-0 bottom-0 w-0.5 bg-white/80"
          style={{ left: `${threshPct}%` }}
          title={`Trigger threshold: ${threshold}${unit}`}
        />
      </div>
    </div>
  );
}

export function SensorGauges({ zone }: { zone: RiskZone }) {
  const rain =
    zone.latest_telemetry?.rainfall_mm_hr ??
    zone.sensors.find((s) => s.type === "RAINFALL")?.last_reading ??
    0;
  const soil =
    zone.latest_telemetry?.soil_moisture_pct ??
    zone.sensors.find((s) => s.type === "SOIL_MOISTURE")?.last_reading ??
    0;
  const tilt =
    zone.latest_telemetry?.slope_tilt_deg ??
    zone.sensors.find((s) => s.type === "SLOPE_TILT")?.last_reading ??
    0;

  return (
    <div className="grid grid-cols-2 gap-2.5 xl:grid-cols-4">
      <MeterCard
        label="Rainfall"
        value={rain}
        unit=" mm/hr"
        max={200}
        threshold={zone.thresholds.rainfall_watch}
        icon={<CloudRain className="h-3.5 w-3.5 text-sky-400" />}
        accentClass="bg-sky-500"
      />
      <MeterCard
        label="Soil Moisture"
        value={soil}
        unit="%"
        max={100}
        threshold={zone.thresholds.soil_moisture_warning}
        icon={<Droplets className="h-3.5 w-3.5 text-cyan-400" />}
        accentClass="bg-cyan-500"
      />
      <MeterCard
        label="Slope Tilt"
        value={tilt}
        unit="°"
        max={50}
        threshold={zone.thresholds.slope_tilt_critical}
        icon={<Mountain className="h-3.5 w-3.5 text-amber-400" />}
        accentClass="bg-amber-500"
      />
      <MeterCard
        label="Risk Score"
        value={zone.risk_score}
        unit="/100"
        max={100}
        threshold={80}
        icon={<Gauge className="h-3.5 w-3.5 text-emerald-400" />}
        accentClass="bg-emerald-500"
      />
    </div>
  );
}
