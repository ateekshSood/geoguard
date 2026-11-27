# GeoGuard — Landslide Early Warning & Rescue Orchestration Demo

Real-time landslide monitoring, multi-tier risk evaluation, evacuation routing, and rescue dispatch demo implementing OOAD/GoF design patterns and UML state machines.

## Architecture & Design Patterns

| Pattern / Diagram | Location | Implementation |
|---|---|---|
| **Abstract Sensor Hierarchy** | `backend/app/domain/sensors.py` | `Sensor` (ABC) → `RainfallSensor`, `SoilMoistureSensor`, `SlopeTiltSensor` |
| **ITelemetry Contract** | `backend/app/domain/telemetry.py` | `ITelemetry` Protocol + `TelemetryPacket` + Kaggle 0..1 saturation normalization |
| **State Pattern (`ZoneState`)** | `backend/app/domain/zone_states.py` | `SafeState → WatchState → WarningState → CriticalState → SafeState` (with hysteresis & `allClear` guard) |
| **Factory Pattern** | `backend/app/domain/alerts.py` | `AlertFactory.create_alert()` → `WatchAlert`, `WarningAlert`, `CriticalAlert` |
| **Strategy Pattern** | `backend/app/domain/evacuation.py` | `EvacuationPlanner.set_strategy()` → `AdvisoryStrategy`, `PartialEvacuationStrategy`, `FullEvacuationStrategy` |
| **Observer Pattern (`asyncio`)** | `backend/app/domain/observers.py` | `RiskSubject.notify_observers()` using `asyncio.gather` across `CitizenNotifier`, `RescueDispatcher`, `AdminDashboardNotifier` |
| **RescueOperation FSM + Fork/Join** | `backend/app/domain/rescue.py` | `Created → Assigned → EnRoute → ActiveRescue → Completed \| Aborted` with citizen evacuation confirmation guard |

## Quick Start

### 1. Start Backend (FastAPI + WebSockets + `asyncio.Queue`)
```bash
cd backend
uv run uvicorn app.main:app --reload --port 8000
```
*(Defaults to local SQLite; set `DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/geoguard` to run on PostgreSQL + PostGIS.)*

### 2. Start Frontend (React + Vite + Leaflet)
```bash
cd frontend
npm run dev
```
Open **http://localhost:5173/demo** (Unified 3-Portal Control Room), or individual role views:
- `/admin` — Admin Web Dashboard (Leaflet GIS map, gauges, thresholds, rescue assignment, All Clear)
- `/citizen` — Citizen Alert View (simulated SMS/Push, nearest shelter route, Confirm Evacuated)
- `/rescue` — Rescue Team View (step-by-step FSM buttons + Secondary Slide Abort)

### 3. Optional Standalone Edge Simulator CLI
You can control scenarios directly from the top bar in the browser, or stream from a separate terminal:
```bash
cd backend
uv run python simulator/edge_simulator.py --scenario escalation --interval 2
```

### 4. Run All Backend Tests
```bash
cd backend
uv run pytest -v
```

## 2-Minute Live Demo Script
1. Open **http://localhost:5173/demo** (all 3 portals side-by-side).
2. Select **Normal Replay** → click **Start Replay** → gauges update live, zone stays `SAFE`.
3. Switch to **Escalation Replay (Safe→Critical)** → click **Start Replay** (or **Step 1 Row** for slide-by-slide pacing):
   - Watch `Safe → Watch → Warning → Critical` transitions live on the Leaflet polygon & GoF Pattern Trace panel.
   - On `Critical`, Citizen Portal receives SMS + nearest shelter route and Rescue Portal receives the new mission.
4. Click **Confirm Evacuated** for citizens in the Citizen column while stepping Rescue through `assignTeam() → teamDeparted() → arrivedAtZone() → allCitizensEvacuated()` to close the **Fork/Join** loop.
5. Once sensors drop back to normal, click **Grant All Clear** in Admin → `Critical → Safe`.
6. Optional 20s finale: switch to **Secondary Slide Abort** → advance to `ACTIVE_RESCUE` → watch tilt breach `38°` and trigger **Abort [severeSecondarySlide]**.
