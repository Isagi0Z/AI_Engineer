# Orchestration API

FastAPI control plane for the synthesis engine. Integrates with `DemoRunner` (phases 1→4, validate/repair loops).

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Service health + active run id |
| `POST` | `/synthesize` | Full pipeline run |
| `POST` | `/inject-failure` | Corrupt a phase contract (fault injection) |
| `POST` | `/trigger-repair` | Validator + repair router on existing run |
| `GET` | `/runtime-graph` | Runtime graph state (`?run_id=` optional) |
| `GET` | `/metrics` | Metrics snapshot (`?run_id=` optional) |
| `GET` | `/scenarios` | Demo scenario catalog |

Same routes are also mounted under `/api/*` for the dashboard Vite proxy.

## Run

```bash
cd synthesis-engine/backend
pip install fastapi uvicorn pydantic pyyaml
set PYTHONPATH=.
uvicorn api.main:app --reload --port 8000
```

## Example

```bash
curl -X POST http://127.0.0.1:8000/synthesize \
  -H "Content-Type: application/json" \
  -d '{"prompt":"CRM with customers","scenario_id":"crm"}'

curl http://127.0.0.1:8000/metrics
curl http://127.0.0.1:8000/runtime-graph
```

## Response shape (`OrchestrationRunResponse`)

- `phase_summaries` — per-phase timings, contract type, summary dict
- `validation_reports` — cycles, violations, rule ids
- `repair_events` — repair cycles and node counts
- `orchestration_events` — lifecycle event stream
- `runtime_graph` — nodes, startup order, execution events
- `metrics_snapshot` — tokens, repairs, phase pass counts
