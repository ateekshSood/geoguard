export type RiskLevel = "SAFE" | "WATCH" | "WARNING" | "CRITICAL";

export type RescueStatus =
  | "CREATED"
  | "ASSIGNED"
  | "EN_ROUTE"
  | "ACTIVE_RESCUE"
  | "COMPLETED"
  | "ABORTED";

export interface GeoPoint {
  lat: number;
  lon: number;
}

export interface ZoneThresholds {
  rainfall_watch: number;
  rainfall_normal: number;
  soil_moisture_warning: number;
  soil_moisture_drop: number;
  soil_moisture_normal: number;
  slope_tilt_critical: number;
  slope_tilt_normal: number;
  secondary_slide_abort: number;
}

export interface SensorReading {
  sensor_id: string;
  type: "RAINFALL" | "SOIL_MOISTURE" | "SLOPE_TILT";
  unit: string;
  status: string;
  last_reading: number;
}

export interface Shelter {
  shelter_id: string;
  name: string;
  location: GeoPoint;
  capacity: number;
}

export interface Citizen {
  citizen_id: string;
  name: string;
  phone: string;
  location: GeoPoint;
}

export interface TelemetrySnapshot {
  rainfall_mm_hr: number;
  soil_moisture_pct: number;
  slope_tilt_deg: number;
  timestamp: string;
}

export interface RiskZone {
  zone_id: string;
  name: string;
  region: string;
  coordinates: GeoPoint;
  polygon: GeoPoint[];
  current_state: string;
  risk_level: RiskLevel;
  risk_score: number;
  all_clear_granted: boolean;
  active_rescue_in_progress: boolean;
  thresholds: ZoneThresholds;
  sensors: SensorReading[];
  shelters: Shelter[];
  citizens: Citizen[];
  latest_telemetry: TelemetrySnapshot | null;
}

export interface AlertItem {
  alert_id: string;
  zone_id: string;
  level: RiskLevel;
  title: string;
  message: string;
  recommended_action: string;
  risk_score: number;
  channels: string[];
  timestamp: string;
}

export interface EvacuationPlan {
  plan_id: string;
  zone_id: string;
  strategy_name: string;
  level: RiskLevel;
  summary: string;
  instructions: string[];
  target_shelter: Shelter | null;
  route_waypoints: GeoPoint[];
  distance_km: number;
  estimated_evacuees: number;
  requires_rescue_dispatch: boolean;
}

export interface EvacuationProgress {
  expected_citizen_ids: string[];
  confirmed_citizen_ids: string[];
  confirmed_count: number;
  total_citizens: number;
  is_all_confirmed: boolean;
}

export interface RescueLogEntry {
  from: string | null;
  to: string;
  note: string;
  timestamp: string;
}

export interface RescueOperation {
  operation_id: string;
  zone_id: string;
  alert_id: string;
  assigned_team_id: string | null;
  status: RescueStatus;
  evacuation_plan: EvacuationPlan | null;
  evacuation_progress: EvacuationProgress;
  created_at: string;
  completed_at: string | null;
  abort_reason: string | null;
  status_log: RescueLogEntry[];
  metrics: Record<string, unknown> | null;
}

export interface RescueTeam {
  team_id: string;
  name: string;
  base_location: GeoPoint;
  members_count: number;
  status: string;
}

export interface PatternTrace {
  pattern: string;
  component: string;
  action: string;
  details: string;
  timestamp: string;
}

export interface ZoneHistory {
  zone_id: string;
  telemetry: TelemetrySnapshot[];
  assessments: {
    assessment_id: string;
    risk_score: number;
    level: RiskLevel;
    timestamp: string;
  }[];
  alerts: AlertItem[];
  pattern_traces: PatternTrace[];
}

export interface CitizenViewData {
  zone: RiskZone;
  latest_alert: AlertItem | null;
  evacuation_plan: EvacuationPlan | null;
  active_rescue: RescueOperation | null;
}

export interface SimulatorStatus {
  running: boolean;
  zone_id: string | null;
  scenario: string | null;
  row_index: number;
  total_rows: number;
  interval_sec: number;
  loop: boolean;
  available_scenarios: {
    name: string;
    filename: string;
    rows: number;
  }[];
}

export interface TelemetryUpdatePayload {
  zone: RiskZone;
  assessment: {
    assessment_id: string;
    risk_score: number;
    level: RiskLevel;
    is_critical: boolean;
    timestamp: string;
  };
  previous_state: string;
  current_state: string;
  state_changed: boolean;
  evacuation_triggered: boolean;
  secondary_slide_detected: boolean;
  alert: AlertItem | null;
  evacuation_plan: EvacuationPlan | null;
  rescue_operation: RescueOperation | null;
  rescue_created: boolean;
  pattern_traces: PatternTrace[];
}

export interface SecondarySlideWarning {
  zone_id: string;
  slope_tilt_deg: number;
  threshold_deg: number;
  active_operation_id: string | null;
  timestamp: string;
}

export interface WsEnvelope {
  event: string;
  room?: string;
  data?: unknown;
}
