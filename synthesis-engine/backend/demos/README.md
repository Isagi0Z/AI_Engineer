# Synthesis Engine — Demo Scenarios

Realistic SaaS-style prompts that exercise the full orchestration stack:

`UserPrompt` → **Phase 1** (semantic IR) → **Phase 2** (blueprint) → **Phase 3** (AppSpec) → **Phase 4** (RuntimeGraph), with **ValidatorRouter** and **RepairRouter** at each boundary.

## Scenarios

| ID | Title | Focus |
|----|-------|--------|
| `crm` | B2B CRM — Sales Pipeline with Premium Analytics | Customers, deals, kanban, manager approval, Pro gating |
| `lms` | Learning Management System | Courses, enrollment workflow, org roles, subscription tier |
| `inventory` | Inventory & Order Management | Products, warehouses, PO/SO workflows, low-stock events |
| `vague` | Edge Case — Vague Product Vision | Assumptions, defaults, ambiguity flags |
| `conflicting` | Stress Test — Conflicting Requirements | RBAC/API contradictions, repair loops |

Full structured definitions (prompts, expectations, validation risks): [`scenarios.yaml`](scenarios.yaml).

Human-readable summaries: [`SCENARIOS.md`](SCENARIOS.md).

## Quick start

```bash
cd synthesis-engine/backend
pip install pyyaml pytest pydantic

# List scenarios
python -m demos.run_demo --list

# Full pipeline for CRM (simple summary)
python -m demos.run_demo crm

# Full orchestration demo — timings, validators, repairs, runtime graph
python -m demos.demo_runner crm

# Inject fault → validate → repair cycle
python -m demos.demo_runner crm --inject phase3:rbac

# Post-run runtime recovery
python -m demos.demo_runner crm --post-recovery phase4:node_fail

# List fault injection keys
python -m demos.demo_runner --list-injections

# JSON report (CI / debugging)
python -m demos.run_demo lms --json

# Phase 1 only (fast semantic check)
python -m demos.run_demo vague --phases phase1
```

## Programmatic use

```python
from demos.scenarios import get_scenario, load_scenarios
from orchestration.context import OrchestrationContext
from orchestration.engine import SynthesisEngine
from phase1.bootstrap import register_phase1
# ... register phase2–4

scenario = get_scenario("crm")
ctx = OrchestrationContext(run_id=scenario.user_prompt().run_id, user_prompt=scenario.user_prompt())
# await engine.registry.get_phase("phase1").execute(...)
```

## Pytest

```bash
python -m pytest tests/integration/test_demo_scenarios.py -v
```

## Orchestration layers exercised

Every scenario targets:

- **Prompt / composition** — natural-language intake
- **Phase DAG executors** — per-phase internal graphs
- **Validator routing** — category-based merged reports (`P1-*` … `P4-*`)
- **Repair routing** — selective subgraph repair on failure
- **Dependency propagation** — cross-contract and runtime graphs
- **Premium gating** — RBAC + API/UI guards (where specified)

## Expectations vs heuristics

`expected_*` fields describe **intent** for demos and tests. Phase 1 uses a deterministic heuristic extractor; nouns like *Course* or *Warehouse* may fall back to `Record` until ontology patterns are extended. See `validation_risks` in each scenario for likely rule IDs.
