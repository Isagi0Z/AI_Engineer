"""
core.dag.executor
=================
DAGExecutor — runs DAGNodes in topological order with full lifecycle management.

The executor is the only component that actually calls node executors.
Everything else (scheduling, routing, repair) is coordination — the executor
is the single point of execution.

Responsibility split:
    DAGScheduler:  decides WHICH nodes run and in WHAT ORDER
    DAGExecutor:   actually RUNS the nodes and handles outcomes
    OrchestrationContext: receives EVENTS from the executor

Compiler analogy:
    DAGExecutor ≈ the build runner (the part of Make/Ninja that actually
    invokes the compiler processes). The scheduler decides build order;
    the runner manages the subprocess lifecycle.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set, Tuple
from uuid import UUID

from .graph import ExecutionGraph
from .node import DAGNode
from .scheduler import DAGScheduler, SchedulerState
from orchestration.enums import ExecutionMode, NodeExecutionState, OrchestrationEvent


# ---------------------------------------------------------------------------
# Executor Result
# ---------------------------------------------------------------------------

class NodeExecutionResult:
    """Result of executing a single DAGNode."""
    __slots__ = ("node_id", "node_name", "succeeded", "output", "error",
                 "token_usage", "duration_ms")

    def __init__(
        self,
        node_id: UUID,
        node_name: str,
        succeeded: bool,
        output: Optional[Any] = None,
        error: Optional[str] = None,
        token_usage: int = 0,
        duration_ms: float = 0.0,
    ):
        self.node_id    = node_id
        self.node_name  = node_name
        self.succeeded  = succeeded
        self.output     = output
        self.error      = error
        self.token_usage = token_usage
        self.duration_ms = duration_ms


# ---------------------------------------------------------------------------
# DAGExecutor
# ---------------------------------------------------------------------------

class DAGExecutor:
    """
    Executes a DAG of nodes in dependency order with async support.

    The executor drives the scheduler's ready queue, dispatches
    node executors (async callables), handles success/failure outcomes,
    and emits lifecycle events to registered hooks.

    Lifecycle:
        1. Plan is computed by DAGScheduler
        2. Executor runs ready nodes (sequential or parallel batches)
        3. On node success: mark done, propagate to scheduler
        4. On node failure: mark failed, trigger retry or repair
        5. Loop until all nodes are terminal or a fatal failure occurs

    Key design: the executor has NO knowledge of what nodes DO.
    Node executors are opaque async callables injected at runtime by
    the PhaseRegistry. The executor only manages the LIFECYCLE.
    """

    def __init__(
        self,
        graph: ExecutionGraph,
        mode: ExecutionMode = ExecutionMode.HYBRID,
        event_emitter: Optional[Callable] = None,
    ):
        self._graph       = graph
        self._mode        = mode
        self._scheduler   = DAGScheduler(graph, mode)
        self._emit        = event_emitter or self._noop_emitter
        self._outputs: Dict[UUID, Any] = {}    # node_id → output contract/result

    # ── Primary Execution Loop ────────────────────────────────────────────

    async def run(
        self,
        executors: Dict[UUID, Callable[..., Coroutine]],
        context: Any,
        fail_fast: bool = False,
    ) -> Dict[UUID, Any]:
        """
        Execute the entire DAG.

        Args:
            executors:  Maps node_id → async callable(context) → Any
            context:    OrchestrationContext threaded through all calls
            fail_fast:  If True, abort on first critical node failure

        Returns:
            Dict[node_id → output] for all successfully executed nodes.
        """
        plan = self._scheduler.plan()
        state = SchedulerState()

        await self._emit(OrchestrationEvent.RUN_STARTED, context, {
            "graph_id": str(self._graph.graph_id),
            "total_nodes": plan.total_nodes,
            "mode": self._mode,
        })

        while not state.is_complete(self._graph.node_count()):
            ready_nodes = self._scheduler.next_ready(state)

            if not ready_nodes:
                # Check for deadlock: nodes remaining but nothing ready
                if not state.is_complete(self._graph.node_count()):
                    waiting = [
                        n for n in self._graph.nodes.values()
                        if n.state == NodeExecutionState.WAITING
                    ]
                    if waiting:
                        raise RuntimeError(
                            f"DAG deadlock: {len(waiting)} nodes waiting but none ready. "
                            f"Failed nodes: {state.failed_ids}"
                        )
                break

            if self._mode == ExecutionMode.SEQUENTIAL:
                # Execute one node at a time
                node = ready_nodes[0]
                await self._execute_node(node, executors, state, context)
                if fail_fast and node.state == NodeExecutionState.FAILED:
                    break
            else:
                # Execute ready batch in parallel
                tasks = [
                    self._execute_node(node, executors, state, context)
                    for node in ready_nodes
                ]
                results = await asyncio.gather(*tasks, return_exceptions=True)

                # Handle any exceptions from gather
                for node, result in zip(ready_nodes, results):
                    if isinstance(result, Exception):
                        node.mark_failed(str(result))
                        state.mark_failed(node.node_id)

                if fail_fast and state.failed_ids:
                    break

        await self._emit(OrchestrationEvent.RUN_COMPLETED, context, {
            "succeeded": len(state.completed_ids),
            "failed":    len(state.failed_ids),
            "skipped":   len(state.skipped_ids),
        })

        return self._outputs

    # ── Single Node Execution ─────────────────────────────────────────────

    async def _execute_node(
        self,
        node: DAGNode,
        executors: Dict[UUID, Callable],
        state: SchedulerState,
        context: Any,
    ) -> None:
        """Execute a single node and update scheduler state."""
        executor_fn = executors.get(node.node_id)

        if executor_fn is None:
            if node.is_optional:
                node.mark_skipped()
                state.mark_skipped(node.node_id)
                await self._emit(OrchestrationEvent.NODE_SKIPPED, context,
                                 {"node_name": node.name})
                return
            else:
                node.mark_failed(f"No executor registered for node '{node.name}'")
                state.mark_failed(node.node_id)
                return

        node.mark_running()
        state.mark_running(node.node_id)

        await self._emit(OrchestrationEvent.NODE_STARTED, context, {
            "node_id":   str(node.node_id),
            "node_name": node.name,
            "phase":     node.phase,
            "attempt":   node.attempt_count,
        })

        start = datetime.now(timezone.utc)
        try:
            # Inject the upstream outputs so the node can consume them
            upstream_outputs = {
                uid: self._outputs[uid]
                for uid in node.upstream_ids
                if uid in self._outputs
            }
            output = await self._run_with_timeout(
                executor_fn(context, upstream_outputs),
                node.timeout_seconds,
            )
            duration_ms = (datetime.now(timezone.utc) - start).total_seconds() * 1000

            node.mark_succeeded(
                output_id=getattr(output, "contract_id", None)
                or getattr(output, "node_id", None)
            )
            state.mark_completed(node.node_id)
            self._outputs[node.node_id] = output

            await self._emit(OrchestrationEvent.NODE_SUCCEEDED, context, {
                "node_id":    str(node.node_id),
                "node_name":  node.name,
                "duration_ms": duration_ms,
            })

        except asyncio.TimeoutError:
            node.mark_failed(f"Timeout after {node.timeout_seconds}s")
            state.mark_failed(node.node_id)
            await self._emit(OrchestrationEvent.NODE_FAILED, context, {
                "node_id":   str(node.node_id),
                "node_name": node.name,
                "error":     "timeout",
            })

        except Exception as exc:
            error_msg = f"{type(exc).__name__}: {exc}"
            node.mark_failed(error_msg)
            state.mark_failed(node.node_id)
            await self._emit(OrchestrationEvent.NODE_FAILED, context, {
                "node_id":   str(node.node_id),
                "node_name": node.name,
                "error":     error_msg,
            })

    # ── Partial Re-execution (Post-repair) ────────────────────────────────

    async def rerun_dirty(
        self,
        dirty_node_ids: List[UUID],
        executors: Dict[UUID, Callable],
        context: Any,
    ) -> Dict[UUID, Any]:
        """
        Re-execute only the specified dirty nodes and their dependents.

        Called by the orchestrator after a repair cycle:
        1. Rescheduler resets dirty nodes to WAITING
        2. This method re-runs only those nodes (not the full graph)
        3. Returns new outputs for all re-executed nodes

        Compiler analogy: incremental recompilation — only recompile
        the stale targets, not the entire build.
        """
        state = SchedulerState()

        # Mark all non-dirty nodes as already completed
        for node_id, node in self._graph.nodes.items():
            if node_id not in dirty_node_ids:
                if node.state == NodeExecutionState.SUCCEEDED:
                    state.mark_completed(node_id)

        # Reset dirty nodes
        rescheduled = self._scheduler.reschedule_dirty(dirty_node_ids, state)

        # Run the partial graph
        partial_executors = {
            node_id: fn for node_id, fn in executors.items()
            if node_id in {n.node_id for n in rescheduled}
        }

        return await self.run(partial_executors, context, fail_fast=False)

    # ── Helpers ────────────────────────────────────────────────────────────

    @staticmethod
    async def _run_with_timeout(coro: Coroutine, timeout: Optional[float]) -> Any:
        if timeout is None:
            return await coro
        return await asyncio.wait_for(coro, timeout=timeout)

    @staticmethod
    async def _noop_emitter(event: Any, context: Any, payload: Dict) -> None:
        pass
