"""
core.dag.context
================
ExecutionContext — shared mutable state threaded through the DAG.

The ExecutionContext is the single object passed to every node executor.
It provides:
- Access to the OrchestrationContext (run_id, phase contracts, metrics)
- Per-node output storage (upstream outputs available to downstream nodes)
- Event emission channel (nodes emit lifecycle events via this context)
- Configuration access (LLM settings, retry policies, feature flags)

Compiler analogy:
    ExecutionContext ≈ the compiler's compilation unit context —
    the object that carries global state (symbol tables, options,
    diagnostics) through all passes without coupling them directly.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Coroutine, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class NodeOutputStore(BaseModel):
    """
    Thread-safe (within asyncio event loop) output store for DAGNode results.

    Each node stores its output here after successful execution.
    Downstream nodes retrieve their upstream outputs from this store.
    This avoids passing outputs through function arguments, which
    would create tight coupling between node signatures.
    """
    model_config = {"arbitrary_types_allowed": True}

    _store: Dict[UUID, Any] = {}

    def put(self, node_id: UUID, output: Any) -> None:
        self._store[node_id] = output

    def get(self, node_id: UUID) -> Optional[Any]:
        return self._store.get(node_id)

    def get_many(self, node_ids: List[UUID]) -> Dict[UUID, Any]:
        return {nid: self._store[nid] for nid in node_ids if nid in self._store}

    def has(self, node_id: UUID) -> bool:
        return node_id in self._store

    def clear(self) -> None:
        self._store.clear()

    def size(self) -> int:
        return len(self._store)


class ExecutionContext(BaseModel):
    """
    Shared execution context threaded through the entire DAG run.

    Passed to every node executor as the first argument.
    Nodes read config from it and write metrics to it.
    The orchestrator reads metrics from it after the run.
    """
    model_config = {"arbitrary_types_allowed": True}

    # Identity
    context_id: UUID    = Field(default_factory=uuid4)
    run_id:     UUID
    phase_id:   Optional[str] = None

    # Shared state
    output_store: NodeOutputStore = Field(default_factory=NodeOutputStore)

    # Configuration (injected by the orchestrator at context creation)
    config: Dict[str, Any] = Field(default_factory=dict)

    # Accumulated metrics (written by node executors)
    token_usage:  int   = 0
    llm_calls:    int   = 0
    repair_calls: int   = 0

    # Event emitter — injected by the orchestrator
    # Type: async callable(OrchestrationEvent, payload) → None
    _event_emitter: Optional[Any] = None

    # Timing
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def add_tokens(self, count: int) -> None:
        self.token_usage += count

    def add_llm_call(self, tokens: int = 0) -> None:
        self.llm_calls += 1
        self.token_usage += tokens

    def get_config(self, key: str, default: Any = None) -> Any:
        return self.config.get(key, default)

    async def emit(self, event: Any, payload: Dict[str, Any]) -> None:
        """Emit a lifecycle event to all registered hooks."""
        if self._event_emitter:
            try:
                await self._event_emitter(event, self, payload)
            except Exception:
                pass    # hook failures never break the pipeline
