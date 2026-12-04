# CivicResolve AI — Intelligent Civic Infrastructure & Resolution Platform

**CivicResolve AI** is a full-stack, role-based civic intelligence platform built for **Bengaluru, Karnataka** (BBMP urban governance demonstration). It coordinates **Citizens**, **Government Officials**, and **Field Workers** using photographic analysis, visual-spatial duplicate detection, explainable priority scoring, evidence freshness tracking, and verified repair completion workflows.

---

## Core Architecture

- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS (Sandstone & Teal design system), Leaflet + OpenStreetMap (interactive maps, risk heatmap, school/hospital layer, GPS picker), Recharts (analytics & department performance).
- **Backend (`backend/`)**: Python, FastAPI, SQLAlchemy 2.0, PBKDF2 + PyJWT RBAC authentication, OpenCV / Pillow / NumPy image fingerprinting & CV analysis.
- **Database**: Zero-config SQLite (`civicresolve.db`) for immediate local execution, plus full PostgreSQL + PostGIS compatibility (`docker-compose.yml` + `backend/app/data/postgis_init.sql`).

### Key Differentiating Capabilities

1. **Three Role-Based Dashboards + Public Transparency Portal**:
   - **Citizen Dashboard (`/citizen`)**: Registration/login, photo upload, live browser GPS + click-to-pin map correction, AI issue preview, nearby duplicate detection & confirmation linking, complaint tracking, verified ETA display (only when a real work-order deadline exists), before/after gallery, resolution confirmation & 1–5 star feedback.
   - **Government Admin Command (`/admin`)**: 6 overview KPIs, interactive map with Risk Heatmap & Schools/Hospitals layer, multi-faceted filtering, duplicate cluster review (Merge vs Keep Distinct), audited priority score overrides, Smart Resource Allocation (worker scoring by department, skills, availability & proximity), completion evidence review, CSV export, and CSV/GeoJSON/Overpass dataset ingestion.
   - **Field Worker Ops (`/worker`)**: Mobile-friendly work order queue, OpenStreetMap navigation links, `Accepted` → `In Progress` → `Unable to Complete` (obstacle reporting) → `Completed` (strictly blocked unless completion photograph + notes are uploaded).
   - **Public Transparency (`/transparency`)**: Public ledger & map with all reporter PII (names, emails, phones) stripped.

2. **Honest, Pluggable AI Image Analysis (`backend/app/services/ai_vision.py`)**:
   - Computes real SHA-256 hashes, 64-bit perceptual dHashes, and 64-dimensional spatial-color-edge embeddings via OpenCV & NumPy.
   - Supports live multimodal Vision APIs (`GEMINI_API_KEY` via `.env`) and transparently labels local OpenCV heuristic mode (`is_simulated: true`, `adapter_name: demonstration_cv_heuristic`) without claiming heuristic outputs are a trained deep neural network.

3. **Visual + Spatial Duplicate Detection (`backend/app/services/duplicate_detector.py`)**:
   - Evaluates Haversine distance, 64-dim visual embedding cosine similarity, dHash similarity, and category compatibility.
   - **Never merges on GPS proximity alone**: nearby-but-visually-different potholes remain separate (`nearby_distinct`).

4. **Explainable Priority Scoring (`backend/app/services/priority_engine.py`)**:
   - `Priority = 30% Severity + 20% Sensitive Location Proximity + 15% Traffic & Pedestrian Exposure + 15% Confirmation Count + 10% Issue Age + 10% Public Safety Risk`.
   - Uses real `GeographicReferenceData` for school/hospital/transit proximity; if reference coverage is unavailable for a coordinate, marks Sensitive Proximity as `Unknown` rather than fabricating landmarks.

5. **Data Provenance & Honesty**:
   - Separates `official_verified`, `public_sourced` (OSM Bengaluru landmarks), `citizen_live`, and `demonstration` (seeded Bengaluru sample issues) records with retrieval timestamps.

6. **Extended Civic Intelligence & Accessibility Capabilities**:
   - **Voice-to-Complaint Reporting**: Microphone button in the Citizen report form using browser SpeechRecognition (`en-IN` / `kn-IN` / `hi-IN`) with editable transcript and manual typing fallback.
   - **Smart Report Completeness Checker**: Live non-blocking checklist evaluating photo, GPS + address/ward, and description quality with improvement suggestions.
   - **Multilingual Civic Assistant**: English, Kannada (`ಕನ್ನಡ`), and Hindi (`हिन्दी`) UI switcher across the Citizen Portal with Gemini-backed or offline dictionary fallback translation (`POST /api/translate`).
   - **Follow an Issue**: Citizens can follow/unfollow verified civic issues (duplicate follows prevented), view them in a dedicated **Followed Issues** tab, and receive status change notifications.
   - **Deadline Alert System**: Live work-order countdown badges, approaching-deadline highlights (`<12h`), and prominent overdue alerts in Admin Command and Field Worker Ops (`GET /api/admin/deadline-alerts`).
   - **Ask Civic AI**: Compact Admin operations assistant answering ward backlog, critical count, department workload, and overdue queries strictly from live DB metrics (`POST /api/admin/ask-ai`), with a clearly labeled data-driven fallback.
   - **QR-Based Civic Issue Tracking**: Pure-SVG scannable QR code on verified issues opening a privacy-safe public tracker (`/track/:id`, `GET /api/issues/track/{identifier}`) without exposing reporter PII or exact GPS coordinates.
   - **Daily Civic Pulse**: Date- and ward-filterable daily summary (`GET /api/admin/daily-pulse`) showing new reports, resolved reports, critical issues, pending complaints, and 7-day trend charts.

---

## Project Structure

```text
Sahaya/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entrypoint, CORS, static uploads, lifespan seed
│   │   ├── config.py                # Env settings
│   │   ├── database.py              # SQLAlchemy engine & session (SQLite / PostGIS)
│   │   ├── models/models.py         # 16 relational models
│   │   ├── schemas/                 # Pydantic request schemas
│   │   ├── routers/                 # auth, issues, admin, worker, common
│   │   ├── services/                # ai_vision, duplicate_detector, priority_engine, intelligence, geo, seed_data, dataset_ingest
│   │   └── data/postgis_init.sql    # PostGIS extension & spatial index SQL
│   ├── tests/test_civicresolve.py   # End-to-end automated pytest suite
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/              # CivicMap, IssueDetailModal, Navbar, StatusBadges
│   │   ├── context/AuthContext.tsx
│   │   ├── pages/                   # LandingPage, AuthPage, PublicTransparencyPage, CitizenDashboard, AdminDashboard, WorkerDashboard
│   │   ├── services/api.ts
│   │   └── types/index.ts
│   └── package.json
├── docker-compose.yml               # Optional PostgreSQL + PostGIS service
└── .env.example
```

---

## Setup & Exact Run Commands

### 1. Environment Configuration (Optional)
Copy `.env.example` to `.env` if you want to customize database URL or add a live `GEMINI_API_KEY`:
```powershell
copy .env.example .env
```

### 2. Optional PostgreSQL + PostGIS Setup
By default, the backend uses local SQLite (`backend/civicresolve.db`) with zero setup. To run against PostgreSQL + PostGIS:
```powershell
docker compose up -d
# Then set in .env:
# DATABASE_URL=postgresql+psycopg2://civic:civic_secret@localhost:5432/civicresolve
```

### 3. Run the Backend (FastAPI)
```powershell
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload
```
- Interactive OpenAPI / Swagger Docs: `http://localhost:8000/docs`

### 4. Run the Frontend (React + Vite)
In a second terminal:
```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```
- Frontend App URL: `http://localhost:5173`

### 5. Run Automated Tests
```powershell
pytest backend/tests/test_civicresolve.py -v
```

---

## Demonstration Accounts (Hackathon Evaluation)

| Role | Email | Password |
| :--- | :--- | :--- |
| **Citizen** | `ananya.citizen@civicresolve.in` | `Citizen@123` |
| **Citizen 2** | `rohan.blr@civicresolve.in` | `Citizen@123` |
| **Government Admin (BBMP)** | `admin.bbmp@civicresolve.in` | `Admin@123` |
| **Field Worker (Roads)** | `ramesh.roads@civicresolve.in` | `Worker@123` |
| **Field Worker (Electrical)** | `karthik.elec@civicresolve.in` | `Worker@123` |
| **Field Worker (Stormwater)** | `suresh.drain@civicresolve.in` | `Worker@123` |

---

## Key API Endpoints

- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `GET /api/auth/demo-accounts`
- `POST /api/issues/analyze-preview` — Upload image + GPS for AI preview & duplicate candidate check
- `POST /api/issues` — Submit new report or link as confirmation to existing master issue
- `GET /api/issues/public` — Sanitized public transparency feed (no reporter PII)
- `GET /api/issues`, `GET /api/issues/nearby`, `GET /api/issues/{id}`
- `POST /api/issues/{id}/feedback`, `POST /api/issues/{id}/refresh-evidence`
- `POST /api/issues/{id}/follow`, `DELETE /api/issues/{id}/follow`, `GET /api/issues/followed`, `GET /api/issues/track/{identifier}`
- `POST /api/translate` — Multilingual translation (`en` / `kn` / `hi`) with offline fallback
- `GET /api/admin/overview`, `GET /api/admin/analytics`, `GET /api/admin/export-csv`
- `GET /api/admin/daily-pulse`, `GET /api/admin/deadline-alerts`, `POST /api/admin/ask-ai`
- `POST /api/admin/issues/{id}/verify`, `POST /api/admin/issues/{id}/override-priority`, `POST /api/admin/issues/{id}/assign`, `POST /api/admin/issues/{id}/review-completion`
- `POST /api/admin/duplicates/{dup_id}/resolve`, `POST /api/admin/datasets/import`, `POST /api/admin/datasets/fetch-overpass`
- `GET /api/worker/work-orders`, `POST /api/worker/work-orders/{id}/status`, `POST /api/worker/work-orders/{id}/complete`
