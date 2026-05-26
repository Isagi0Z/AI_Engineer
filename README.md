# AI-Native Software Synthesis Engine

A compiler-style system that turns natural-language product intent into **live, contract-driven applications**—without generating static source trees or template scaffolds.

**Live demo:** [https://aiengineer99.netlify.app/](https://aiengineer99.netlify.app/)

---

## Overview

This engine treats software synthesis as a multi-phase compilation pipeline. Each phase produces typed, validated artifacts that feed the next stage. The final output is not a zip of generated files—it is a **runtime assembly** that interprets contracts at execution time:

| Stage | Output | Role |
|-------|--------|------|
| **Phase 1** | Semantic IR | Entities, roles, workflows, constraints from NL |
| **Phase 2** | System Blueprint | Architecture, API topology, RBAC, data relationships |
| **Phase 3** | Executable App Spec | DB, API, UI, RBAC, workflow, and event contracts |
| **Phase 4** | Runtime Graph | DAG orchestration, validators, repair, live interpreters |

Natural language flows through synthesis; contracts flow through a **dynamic runtime** (SQLite, FastAPI, React) with validation, hot repair, and observability built in.

---

## Architecture

```mermaid
flowchart LR
  NL[Natural Language Prompt]
  P1[Phase 1 · Semantic IR]
  P2[Phase 2 · Blueprint]
  P3[Phase 3 · Contracts]
  P4[Phase 4 · Runtime Graph]
  RA[Runtime Assembly]
  DB[(SQLite Runtime)]
  API[FastAPI Runtime]
  UI[React Runtime]
  NL --> P1 --> P2 --> P3 --> P4 --> RA
  RA --> DB
  RA --> API
  RA --> UI
  API --> DB
  UI --> API
```

**Design principles**

- **Runtime interpretation** over code generation—no emitted React pages or FastAPI route files
- **Validator-first** execution with isolated repair subgraphs
- **Deterministic contracts** and graph-based dependency ordering
- **Self-healing** hot reload for DB schema, API routes, and UI subtrees

---

## Features

### Orchestration dashboard

The hosted dashboard is a **systems control panel** for the synthesis engine:

- Prompt input with scenario presets and fault injection
- Phase timeline with expandable contract summaries
- Validation and repair logs
- Runtime graph (nodes, startup order, execution events)
- Metrics (latency, repair counts, run state)
- **Runtime Inspector** — live routes, tables, data, and CRUD tester
- **Live UI runtime** — JSON-driven forms, tables, and layouts

### Dynamic runtime layer

| Layer | Location | Responsibility |
|-------|----------|----------------|
| Database | `backend/runtime/db/` | Contract → SQLite DDL, migrations, CRUD |
| API | `backend/runtime/api/` | Dynamic route mounting, validation, RBAC |
| UI | `dashboard/src/runtime/` | Schema-driven React rendering |
| Assembly | `backend/runtime/assembly.py` | Wire interpreters from `ExecutableAppSpec` |

### Demo scenarios

Built-in SaaS-style scenarios (CRM, LMS, inventory, edge cases) exercise the full pipeline:

```bash
cd synthesis-engine/backend
python -m demos.run_demo --list
python -m demos.demo_runner crm
```

See [`synthesis-engine/backend/demos/README.md`](synthesis-engine/backend/demos/README.md) for details.

---

## Project structure

```
AI_Engineer/
└── synthesis-engine/
    ├── backend/                 # Python synthesis engine + API
    │   ├── api/                 # FastAPI orchestration control plane
    │   ├── core/                # Contracts, DAG, shared types
    │   ├── orchestration/       # Synthesis engine & context
    │   ├── phase1/ … phase4/    # Compiler phases
    │   ├── runtime/             # Dynamic DB / API interpreters
    │   ├── prompts/             # Layered prompt architecture
    │   ├── demos/               # Scenario runner & fault injection
    │   └── tests/
    └── dashboard/               # React + Vite orchestration UI
        └── src/runtime/         # Dynamic UI interpreter
```

---

## Quick start

### Prerequisites

- **Python** 3.9+
- **Node.js** 18+ (for the dashboard)

### 1. Backend API

```bash
cd synthesis-engine/backend
pip install -r requirements.txt
set PYTHONPATH=.          # Windows
# export PYTHONPATH=.     # macOS / Linux
uvicorn api.main:app --reload --port 8000
```

API docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### 2. Dashboard (local)

```bash
cd synthesis-engine/dashboard
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). Vite proxies `/api` → `http://127.0.0.1:8000`.

> **Note:** The [hosted dashboard](https://aiengineer99.netlify.app/) runs in mock/preview mode when no backend is attached. For full live CRUD and synthesis, run the API locally or point the dashboard build at your deployed API.

### 3. Run tests

```bash
cd synthesis-engine/backend
set PYTHONPATH=.
pytest tests/ -q
```

---

## Tech stack

| Area | Stack |
|------|--------|
| Contracts & orchestration | Python, Pydantic v2 |
| Control-plane API | FastAPI, Uvicorn |
| Runtime database | SQLite (metadata-driven) |
| Dashboard | React 19, TypeScript, Vite, Tailwind CSS v4 |
| Hosting (UI) | [Netlify](https://aiengineer99.netlify.app/) |

---

## What this is (and is not)

| This engine **is** | This engine **is not** |
|--------------------|-------------------------|
| A compiler + runtime linker for AI-native apps | A CRUD or low-code template generator |
| Contract-driven, validator-first synthesis | Prompt-to-static-repo scaffolding |
| An orchestration control plane with live repair | A single monolithic code emitter |

---

## Documentation

- [Dashboard README](synthesis-engine/dashboard/README.md) — panels, local dev, build
- [Demos README](synthesis-engine/backend/demos/README.md) — scenarios and fault injection
- [API README](synthesis-engine/backend/api/README.md) — orchestration endpoints
- [Prompt architecture](synthesis-engine/backend/prompts/ARCHITECTURE.md) — layered prompt system

---

## License

Add your license here (e.g. MIT, Apache-2.0).

---

**Demo:** [https://aiengineer99.netlify.app/](https://aiengineer99.netlify.app/)
