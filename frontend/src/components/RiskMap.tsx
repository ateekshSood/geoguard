import { useEffect, useRef } from "react";
import L from "leaflet";
import type { EvacuationPlan, RiskLevel, RiskZone } from "../types/geoguard";

const LEVEL_COLORS: Record<RiskLevel, string> = {
  SAFE: "#10b981",
  WATCH: "#0ea5e9",
  WARNING: "#f59e0b",
  CRITICAL: "#f43f5e",
};

interface RiskMapProps {
  zones: RiskZone[];
  selectedZoneId: string;
  onSelectZone?: (zoneId: string) => void;
  evacuationPlan?: EvacuationPlan | null;
  heightClass?: string;
}

export function RiskMap({
  zones,
  selectedZoneId,
  onSelectZone,
  evacuationPlan,
  heightClass = "h-64",
}: RiskMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const lastFocusedZoneRef = useRef<string | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [30.4021, 78.088],
      zoom: 12,
      zoomControl: true,
    });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);
    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = group;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;

    group.clearLayers();

    for (const zone of zones) {
      const color = LEVEL_COLORS[zone.risk_level];
      const isSelected = zone.zone_id === selectedZoneId;

      if (zone.polygon.length >= 3) {
        const latlngs = zone.polygon.map((p) => [p.lat, p.lon] as [number, number]);
        const poly = L.polygon(latlngs, {
          color,
          fillColor: color,
          fillOpacity: isSelected ? 0.34 : 0.18,
          weight: isSelected ? 3 : 1.5,
        });
        poly.bindTooltip(
          `<strong>${zone.name}</strong><br/>State: ${zone.risk_level} (${zone.risk_score}/100)`,
          { sticky: true }
        );
        if (onSelectZone) {
          poly.on("click", () => onSelectZone(zone.zone_id));
        }
        poly.addTo(group);
      }

      const centerMarker = L.circleMarker([zone.coordinates.lat, zone.coordinates.lon], {
        radius: isSelected ? 8 : 6,
        color: "#ffffff",
        weight: 2,
        fillColor: color,
        fillOpacity: 1,
      });
      centerMarker.bindPopup(
        `<strong>${zone.name}</strong><br/>Level: ${zone.risk_level}<br/>Citizens: ${zone.citizens.length}`
      );
      if (onSelectZone) {
        centerMarker.on("click", () => onSelectZone(zone.zone_id));
      }
      centerMarker.addTo(group);

      // Render safe shelter markers for selected zone
      if (isSelected) {
        for (const shelter of zone.shelters) {
          const shelterMarker = L.circleMarker([shelter.location.lat, shelter.location.lon], {
            radius: 7,
            color: "#ffffff",
            weight: 2,
            fillColor: "#22c55e",
            fillOpacity: 1,
          });
          shelterMarker.bindTooltip(
            `Safe Shelter: ${shelter.name} (Cap: ${shelter.capacity})`,
            { direction: "top" }
          );
          shelterMarker.addTo(group);
        }
      }
    }

    // Render active evacuation route polyline if available
    if (evacuationPlan && evacuationPlan.route_waypoints.length >= 2) {
      const routePts = evacuationPlan.route_waypoints.map(
        (p) => [p.lat, p.lon] as [number, number]
      );
      L.polyline(routePts, {
        color: "#34d399",
        weight: 4,
        dashArray: "8 6",
        opacity: 0.95,
      })
        .bindTooltip(
          `Safe Evacuation Route → ${evacuationPlan.target_shelter?.name ?? "Shelter"} (${evacuationPlan.distance_km} km)`
        )
        .addTo(group);
    }

    const activeZone = zones.find((z) => z.zone_id === selectedZoneId);
    if (activeZone && lastFocusedZoneRef.current !== selectedZoneId) {
      lastFocusedZoneRef.current = selectedZoneId;
      map.flyTo([activeZone.coordinates.lat, activeZone.coordinates.lon], 13, {
        duration: 0.6,
      });
    }
  }, [zones, selectedZoneId, evacuationPlan, onSelectZone]);

  return (
    <div
      ref={containerRef}
      className={`w-full overflow-hidden rounded-xl border border-slate-800 ${heightClass}`}
    />
  );
}
