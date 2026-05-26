# Layered Prompt Architecture

Compiler-grade prompt system for the AI-native software synthesis engine.

## Seven layers

| Layer | Directory | Role | May generate? |
|-------|-----------|------|----------------|
| **Global** | `global/` | Constitution, output rules, layer policies | No |
| **Orchestrator** | `orchestrator/` | Dispatch, gating, routing | No |
| **Phase** | `phaseN/phase_pass.prompt.txt` | Pass header / scope boundary | No |
| **Agent** | `phaseN/agents/`, `generators/`, etc. | Modular synthesis units | Yes (scoped) |
| **Validator** | `phaseN/validators/`, `validators/` | Diagnostics only | No |
| **Repair** | `phaseN/repair/`, `runtime/` | Subgraph patches | Patch only |
| **Runtime** | `runtime/`, `phase4/` | Live execution | Execute/repair |

## Python API

```python
from prompts import (
    PromptRegistry,
    PromptLoader,
    PromptCompositionEngine,
    PromptContextManager,
    create_default_registry,
)

registry = create_default_registry()
ctx = PromptContextManager()
ctx.put("canonicalized_prompt", "...")
ctx.put("planner_subtree", {...})

engine = PromptCompositionEngine(registry)
composed = engine.compose(
    "phase1.agents.entity_extract",
    ctx.build_for_prompt(registry.get_or_raise("phase1.agents.entity_extract").metadata),
)
messages = composed.to_messages()
```

## Template format

Templates use YAML frontmatter + Markdown body with `{{ slot_name }}` placeholders.

```yaml
---
prompt_id: phase1.agents.entity_extract
layer: agent
role: generate
phase: phase1
temperature: 0.1
output_schema: EntityAgentOutput
context_slots: [canonicalized_prompt, planner_subtree]
forbidden_actions: [validate, repair]
---
# AGENT PASS — ENTITY EXTRACTION
...
```

## Composition order

1. `global.system_constitution`
2. `global.output_constraints`
3. Layer policy (`validation_policy` | `repair_policy` | `runtime_policy`)
4. Explicit `composes_with` entries
5. `phaseN.phase_pass` header
6. Unit template (user message for generators/repair; system for validators)

Enforced by `PromptCompositionEngine` — orchestrator prompts cannot use `GENERATE` role.

## Context slots

`PromptContextManager` injects **only** slots listed in `context_slots` / `required_slots`.
Repair passes use `build_subgraph_context()` to strip full-phase contracts.

## MCP readiness

- `mcp_tool_slots` — named injection points for future tool results
- `tool_affinity` — documentation for suggested external tools
- `mcp_compatible` — flag for templates safe to run with tools

## File naming

- `*.prompt.txt` — full metadata (preferred)
- `*.txt` — legacy scaffold paths (still loaded)

## Why this matters

See project constitution — prompts are **compiler passes**, not chat sessions.
