import type {
  CitizenViewData,
  RescueOperation,
  RescueTeam,
  RiskZone,
  SimulatorStatus,
  ZoneHistory,
  ZoneThresholds,
} from "../types/geoguard";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<{ status: string; db_backend: string }>("/api/health"),

  listZones: async () => (await request<{ zones: RiskZone[] }>("/api/zones")).zones,

  createZone: (payload: {
    zone_id: string;
    name: string;
    region: string;
    lat: number;
    lon: number;
    thresholds?: Partial<ZoneThresholds>;
  }) =>
    request<RiskZone>("/api/zones", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  patchThresholds: (zoneId: string, thresholds: Partial<ZoneThresholds>) =>
    request<RiskZone>(`/api/zones/${zoneId}/thresholds`, {
      method: "PATCH",
      body: JSON.stringify(thresholds),
    }),

  grantAllClear: (zoneId: string) =>
    request<unknown>(`/api/zones/${zoneId}/all-clear`, { method: "POST" }),

  resetZone: (zoneId: string) =>
    request<RiskZone>(`/api/zones/${zoneId}/reset`, { method: "POST" }),

  zoneHistory: (zoneId: string, limit = 30) =>
    request<ZoneHistory>(`/api/zones/${zoneId}/history?limit=${limit}`),

  citizenView: (zoneId: string) =>
    request<CitizenViewData>(`/api/zones/${zoneId}/citizen-view`),

  listRescueTeams: async () =>
    (await request<{ teams: RescueTeam[] }>("/api/rescue-teams")).teams,

  listRescueOps: async (params?: { zone_id?: string; team_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.zone_id) qs.set("zone_id", params.zone_id);
    if (params?.team_id) qs.set("team_id", params.team_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return (await request<{ operations: RescueOperation[] }>(`/api/rescue-operations${suffix}`))
      .operations;
  },

  assignRescueTeam: (opId: string, teamId: string) =>
    request<RescueOperation>(`/api/rescue-operations/${opId}/assign`, {
      method: "POST",
      body: JSON.stringify({ team_id: teamId }),
    }),

  transitionRescue: (
    opId: string,
    action:
      | "team_departed"
      | "arrived_at_zone"
      | "all_citizens_evacuated"
      | "abort_secondary_slide",
    opts?: { on_site_override?: boolean; abort_reason?: string }
  ) =>
    request<RescueOperation>(`/api/rescue-operations/${opId}/transition`, {
      method: "POST",
      body: JSON.stringify({
        action,
        on_site_override: opts?.on_site_override ?? false,
        abort_reason: opts?.abort_reason ?? null,
      }),
    }),

  confirmCitizenEvacuation: (opId: string, citizenId: string) =>
    request<RescueOperation>(`/api/rescue-operations/${opId}/confirm-evacuation`, {
      method: "POST",
      body: JSON.stringify({ citizen_id: citizenId }),
    }),

  simulatorStatus: () => request<SimulatorStatus>("/api/simulator/status"),

  startSimulator: (payload: {
    zone_id: string;
    scenario: string;
    interval_sec: number;
    loop?: boolean;
    reset_zone?: boolean;
  }) =>
    request<SimulatorStatus>("/api/simulator/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  stopSimulator: () => request<SimulatorStatus>("/api/simulator/stop", { method: "POST" }),

  stepSimulator: (zoneId: string, scenario: string) =>
    request<{ simulator: SimulatorStatus; evaluation: unknown }>("/api/simulator/step", {
      method: "POST",
      body: JSON.stringify({ zone_id: zoneId, scenario }),
    }),
};
