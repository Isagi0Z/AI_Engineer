"""
phase4.repair.runtime_repair
============================
RuntimeRepairAgent — hot repair of affected runtime subgraphs.
"""

from __future__ import annotations

from typing import Any, List

from core.contracts.enums import RepairStrategy, RuntimeStatus
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.phase4_contracts import RuntimeGraph
from core.contracts.repair_contracts import RepairInstruction, RepairResult
from orchestration.interfaces import IRepairAgent

from phase4.assembly.assembly_planner import DynamicRuntimeAssemblyPlanner
from phase4.compiler.runtime_compiler import RuntimeCompilationEngine
from phase4.graph.execution_graph import UnifiedExecutionGraphBuilder
from phase4.repair.hot_patcher import HotPatcher
from phase4.runtime_graph_builder import RuntimeGraphBuilder
from phase4.runtime_loader import RuntimeLoader
from phase4.state import Phase4ExecutionState


_PASS_MAP = {
    "structural": ["plan", "load_all", "finalize"],
    "runtime": ["load_all", "finalize"],
    "dependency": ["plan", "graph", "finalize"],
    "workflow": ["workflow", "event_bus", "bind", "finalize"],
    "semantic": ["load_all", "finalize"],
}


class RuntimeRepairAgent(IRepairAgent):
    def __init__(self) -> None:
        self._planner = DynamicRuntimeAssemblyPlanner()
        self._compiler = RuntimeCompilationEngine()
        self._graph = UnifiedExecutionGraphBuilder()
        self._loader = RuntimeLoader()
        self._patcher = HotPatcher()
        self._builder = RuntimeGraphBuilder()

    @property
    def agent_id(self) -> str:
        return "phase4.runtime_repair"

    @property
    def phase_id(self) -> str:
        return "phase4"

    @property
    def handles_categories(self) -> List[str]:
        return ["structural", "runtime", "dependency", "workflow", "semantic"]

    async def repair(
        self,
        instruction: RepairInstruction,
        contract: RuntimeGraph,
        context: Any,
    ) -> RepairResult:
        app_spec = context.get_phase_output("phase3")
        if app_spec is None or not isinstance(app_spec, ExecutableAppSpec):
            return RepairResult(
                instruction_id=instruction.node_id,
                run_id=instruction.run_id,
                phase="phase4",
                is_successful=False,
                error="Phase 3 ExecutableAppSpec required in context",
            )

        category = "runtime"
        if instruction.targets:
            category = instruction.targets[0].repair_context.get("category", "runtime")

        state = Phase4ExecutionState(
            app_spec=app_spec,
            planned_nodes=list(contract.nodes),
            planned_edges=list(contract.edges),
            execution_graph=contract.execution_graph,
            startup_order=[n.name for n in contract.nodes],
        )

        passes = _PASS_MAP.get(category, ["load_all", "finalize"])
        seen: set[str] = set()
        for p in passes:
            if p not in seen:
                seen.add(p)
                await self._run_pass(state, p, contract, instruction)

        new_graph = self._builder.build(state)
        new_graph.run_id = contract.run_id
        new_graph.contract_id = contract.contract_id
        new_graph.heal_attempts = contract.heal_attempts + 1
        new_graph.total_heals = contract.total_heals + 1

        return RepairResult(
            instruction_id=instruction.node_id,
            run_id=instruction.run_id,
            phase="phase4",
            is_successful=True,
            repaired_node_ids=instruction.target_node_ids(),
            patched_values={"__full_runtime_graph__": new_graph.model_dump(mode="json")},
            strategy_used=RepairStrategy.REPHRASE,
        )

    async def _run_pass(
        self,
        state: Phase4ExecutionState,
        pass_name: str,
        contract: RuntimeGraph,
        instruction: RepairInstruction,
    ) -> None:
        if pass_name == "plan":
            await self._planner.plan(state)
        elif pass_name == "graph":
            await self._graph.build(state)
        elif pass_name == "compile":
            await self._compiler.compile(state)
        elif pass_name == "workflow":
            await self._loader.load_workflow(state)
        elif pass_name == "event_bus":
            await self._loader.load_event_bus(state)
        elif pass_name == "bind":
            await self._loader.bind_runtimes(state)
        elif pass_name == "load_all":
            await self._compiler.compile(state)
            target_names = [
                contract.get_node_by_id(nid).name
                for nid in instruction.target_node_ids()
                if contract.get_node_by_id(nid)
            ]
            failed = [n.name for n in contract.nodes if n.status == RuntimeStatus.FAILED]
            names = target_names or failed or [n.name for n in contract.nodes]
            await self._patcher.patch_nodes(state, names)
            await self._loader.bind_runtimes(state)
            await self._loader.start_runtimes(state)
        elif pass_name == "finalize":
            pass
