# Synthesis Orchestration Dashboard

Systems control panel for the AI synthesis engine (not a product UI).

**Stack:** React · Vite · Tailwind CSS v4

## Panels

1. **Prompt input** — scenario preset, NL prompt, fault injection, execute
2. **Phase timeline** — phases 1→4 with expandable contract summaries
3. **Validation log** — rule IDs and messages per cycle
4. **Repair log** — repair cycles and node counts
5. **Runtime graph** — nodes, startup order, execution events
6. **Metrics** — timings, repair counts, run state
7. **Runtime actions** — validate, inject fault, hot reload, repair

## Run locally

### Terminal 1 — API (from `synthesis-engine/backend`)

```bash
pip install fastapi uvicorn pydantic pyyaml
cd synthesis-engine/backend
uvicorn api.main:app --reload --port 8000
```

### Terminal 2 — Dashboard

```bash
cd synthesis-engine/dashboard
npm install
npm run dev
```

Open http://localhost:5173

The Vite dev server proxies `/api` → `http://127.0.0.1:8000`.

### Mock mode

If the API is not running, the dashboard uses embedded mock data so you can preview the UI.

## Build

```bash
npm run build
```
