<div align="center">
  <img src="frontend/public/favicon.png" alt="Cadence Logo" width="72" height="72" />
  <h1>Cadence</h1>
  <p><strong>Calm, capacity-aware daily planning with live voice AI</strong></p>

  [![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
  [![React](https://img.shields.io/badge/React%2019-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)](https://react.dev/)
  [![Sarvam AI](https://img.shields.io/badge/Sarvam%20AI-Voice%20%26%20LLM-6366F1?style=for-the-badge)](https://www.sarvam.ai/)
</div>

Cadence is a personal productivity and capacity-aware daily planning application. It combines deterministic capacity scheduling, explainable ML priority scoring, a voice-to-dashboard agent, and optional Sarvam AI with deterministic rules fallback.

## Screenshots

### Landing Page
![Cadence Landing Page](img/landing-preview.png)

![Assistant Categories](img/landing-categories.jpg)

![Always Learning From You](img/landing-learning.png)

![Connected Apps](img/landing-integrations.jpg)

![Instant Intelligence](img/landing-intelligence.png)

![Get Familiar CTA](img/landing-cta.jpg)

### Dashboard
![Cadence Dashboard](img/dashboard-preview.png)

### Planner
![Cadence Planner](img/planner-preview.png)

### Insights
![Cadence Insights](img/insights-preview.png)

### Cadence AI Assistant
![Cadence AI Assistant](img/assistant-preview.png)

### Tasks
![Cadence Tasks](img/tasks-preview.png)

## Architecture

```mermaid
flowchart LR
    U[Browser / React + TypeScript] -->|"HttpOnly guest cookie / REST"| API[FastAPI /api/v1]
    U -->|"Microphone / text"| API
    API --> GUEST[Guest Sessions & Users]
    API --> PROF[Profile & Extract]
    API --> TASK[Projects, Tasks & Events]
    API --> PLAN[Capacity Planner]
    API --> ML[ML Priority Predictor]
    API --> AI[AI Assistant]
    API --> AN[Analytics & Insights]
    PLAN --> DB[(PostgreSQL + Alembic)]
    TASK --> DB
    PROF --> DB
    AI -->|"SARVAM_API_KEY set"| SAR[Sarvam AI API]
    AI -->|"Fallback / unconfigured"| RULES[Deterministic Rules]
```

## Built On

- **Backend Scaffold:** [`fastapi/full-stack-fastapi-template`](https://github.com/fastapi/full-stack-fastapi-template) (MIT License) — FastAPI, SQLModel, Alembic, PostgreSQL, pytest, ruff, mypy, and ty.
- **Frontend Foundation:** React 19, TypeScript, Vite, TanStack Router, TanStack Query, Tailwind CSS v4, Radix UI, and Recharts.
- **Landing Visual Source:** Ported from `frontend/landing-source/` (SmartAssistant Webflow export) into a clean React `LandingPage` component with Webflow/BRIX promo badges removed.

All Cadence domain logic—profile & onboarding extraction, capacity-aware planner, synthetic ML priority pipeline, Sarvam/rules AI provider, voice input, and analytics—was built specifically for this project.

## Local Setup

### Prerequisites
- Python 3.14+ with `uv`
- Node.js 20+ with `npm`
- PostgreSQL (or `docker compose up -d db`)

### 1. Environment
Copy `.env.example` to `.env` and set `DATABASE_URL` and `POSTGRES_PASSWORD`. The default local database configuration targets the persistent `app-db-data` Docker volume.
Optionally set `SARVAM_API_KEY` to enable Sarvam AI. Without a key or when Sarvam is unavailable, the app uses deterministic rules.

Cadence uses persistent guest sessions; there is no email/password login or signup. Guest access is stored in a 400-day HttpOnly cookie. Export a backup from Settings before clearing browser data, because clearing it removes access to that guest workspace.

### 2. Backend
```bash
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.seed_demo   # optional: creates demo@cadence.app (sample data)
uv run fastapi dev app/main.py
```

> **Sample Demo Data:** Running `python -m app.seed_demo` creates a clearly labelled sample workspace in the database. It has no usable password or login.

### 3. Frontend
```bash
cd frontend
npm install
npm run dev
```

To build production assets into `backend/app/frontend/`:
```bash
cd frontend
npm run build
```

## API Summary (`/api/v1`)

| Area | Endpoints |
| --- | --- |
| Guest sessions | `GET/POST /guest/session` (400-day HttpOnly cookie; only a hash is stored) |
| Profile & Onboarding | `GET/PUT /profile`, `POST /profile/extract`, `POST /profile/extract-preview` (public, 5/hr/IP), `GET /profile/export`, `POST /backup/import` (merge), `POST /backup/reset` (explicit confirmation) |
| Projects & Tasks | `GET/POST /projects`, `PATCH/DELETE /projects/{id}`, `GET/POST /tasks`, `PATCH/DELETE /tasks/{id}`, `PATCH /tasks/{id}/priority` |
| Focus timer | `GET /timer/active`, `POST /timer/sessions`, `POST /timer/active/{pause,resume,complete}`, `DELETE /timer/active` |
| Capacity Planner | `GET /planner/today?date=YYYY-MM-DD&timezone=IANA` |
| ML Priority | `GET /ml/model-info` (metrics & version), plus auto-prediction on `POST /tasks` |
| AI & Voice Agent | `POST /ai/suggestions`, `POST /ai/summary`, `POST /tasks/parse`, `POST /ai/voice-command` (20 calls/user/hr) |
| Analytics | `GET /analytics/overview`, `GET /analytics/trend`, `GET /analytics/categories`, `GET /analytics/accuracy` |

## ML Priority Model

- **Location:** `backend/app/ml/` (`generate_data.py`, `train.py`, `predictor.py`, `artifacts/model.joblib`, `artifacts/metrics.json`).
- **Dataset:** 3,000 seeded synthetic tasks (`seed=42`, 80/20 stratified split: 2,400 train / 600 test, 10% label noise).
- **Holdout Metrics (Synthetic Data):**
  - `rules_baseline`: accuracy `0.890`, macro F1 `0.8815`
  - `random_forest` (deployed): accuracy `0.765`, macro F1 `0.7575`
  - `logistic_regression`: accuracy `0.705`, macro F1 `0.7014`
- **Disclaimer:** Metrics are evaluated on a 20% stratified holdout of 3,000 seeded synthetic tasks with 10% label noise, not real-world user outcomes.

## AI Fallback Design

- `backend/app/ai/provider.py` defines the `LLMProvider` protocol.
- `SarvamProvider` (`sarvam.py`) is the only external AI provider when `SARVAM_API_KEY` is configured (`source: "ai"`).
- If neither key is set or an upstream request fails/times out, Cadence automatically falls back to `RulesProvider` (`rules.py`) returning `source: "rules"`.
- `POST /api/v1/ai/voice-command` powers the **Cadence Live Voice-to-Dashboard Agent** (`VoiceAgentBar` on `/today`), executing `create_task`, `start_task`, `complete_task`, and `replan` actions in real time with `speechSynthesis` replies.
- Every AI response displays its `ai` or `rules` source badge in the UI, and suggested tasks require explicit user confirmation ("Add as task") before being created.

## Limitations

- Rate limiting (`preview_rate_limiter` at 5/hr/IP and `ai_rate_limiter` at 20/hr/user) is in-memory per process; multi-worker deployments should swap in Redis-backed counters.
- Sarvam voice availability and realtime performance depend on the upstream service, browser microphone permissions, and network quality; text input remains available.
- The ML priority model is trained on synthetic data and serves as an explainable starting suggestion rather than a substitute for user judgement.

## AI Tools Used

- Built with **Antigravity** (Google Deepmind agentic coding assistant) for backend/frontend scaffolding, test generation, and documentation.

## Hosting / Production

- Backend binds to `0.0.0.0` and reads `PORT` from the environment (default 8000).
- Required env vars: `DATABASE_URL`, `PROJECT_NAME`, `BACKEND_CORS_ORIGINS`, `PORT`.
- Health check: `GET /health` (DB readiness: `GET /api/v1/utils/health-check/`).
- Run migrations: `cd backend && alembic upgrade head`.
- Start backend: `cd backend && fastapi run --host 0.0.0.0 --port ${PORT:-8000}`.
