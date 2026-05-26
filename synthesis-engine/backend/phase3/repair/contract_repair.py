"""
phase3.repair.contract_repair
=============================
Selective contract subgraph repair for Phase 3.
"""

from __future__ import annotations

from typing import Any, List

from core.contracts.enums import RepairStrategy
from core.contracts.phase2_contracts import ExecutableSystemBlueprint
from core.contracts.phase3_contracts import ExecutableAppSpec
from core.contracts.repair_contracts import RepairInstruction, RepairResult
from orchestration.interfaces import IRepairAgent

from phase3.appspec_builder import AppSpecBuilder
from phase3.generators.api_synthesizer import APIContractSynthesizer
from phase3.generators.db_synthesizer import DBSchemaSynthesizer
from phase3.generators.rbac_synthesizer import RBACContractSynthesizer
from phase3.generators.ui_synthesizer import UISchemaSynthesizer
from phase3.generators.workflow_synthesizer import WorkflowContractSynthesizer
from phase3.graph.contract_dependency_graph import ContractDependencyGraphBuilder
from phase3.metadata.runtime_metadata import RuntimeMetadataSynthesizer
from phase3.state import Phase3ExecutionState
from phase3.types.type_registry import TypeRegistry


_PASS_MAP = {
    "structural": ["db_schema", "api_contract", "ui_schema", "contract_graph"],
    "semantic": ["db_schema", "api_contract", "ui_schema", "contract_graph"],
    "contract": ["api_contract", "ui_schema", "contract_graph"],
    "rbac": ["rbac_contract", "api_contract", "contract_graph"],
    "workflow": ["workflow_contract", "contract_graph"],
    "runtime": ["runtime_metadata"],
    "dependency": ["contract_graph"],
}


class ContractRepairAgent(IRepairAgent):
    def __init__(self) -> None:
        self._db = DBSchemaSynthesizer()
        self._api = APIContractSynthesizer()
        self._ui = UISchemaSynthesizer()
        self._rbac = RBACContractSynthesizer()
        self._workflow = WorkflowContractSynthesizer()
        self._runtime = RuntimeMetadataSynthesizer()
        self._graph = ContractDependencyGraphBuilder()
        self._builder = AppSpecBuilder()

    @property
    def agent_id(self) -> str:
        return "phase3.contract_repair"

    @property
    def phase_id(self) -> str:
        return "phase3"

    @property
    def handles_categories(self) -> List[str]:
        return ["structural", "semantic", "contract", "rbac", "workflow", "runtime", "dependency"]

    async def _run(self, state: Phase3ExecutionState, pass_name: str) -> None:
        if pass_name == "canonical_types":
            state.type_registry = TypeRegistry.from_entities(state.blueprint.data_relationships.entities)
        elif pass_name == "db_schema":
            await self._db.synthesize(state)
        elif pass_name == "api_contract":
            await self._api.synthesize(state)
        elif pass_name == "rbac_contract":
            await self._rbac.synthesize(state)
        elif pass_name == "workflow_contract":
            await self._workflow.synthesize(state)
        elif pass_name == "ui_schema":
            await self._ui.synthesize(state)
        elif pass_name == "runtime_metadata":
            await self._runtime.synthesize(state)
        elif pass_name == "contract_graph":
            await self._graph.build(state)

    async def repair(
        self,
        instruction: RepairInstruction,
        contract: ExecutableAppSpec,
        context: Any,
    ) -> RepairResult:
        blueprint = context.get_phase_output("phase2")
        if blueprint is None or not isinstance(blueprint, ExecutableSystemBlueprint):
            return RepairResult(
                instruction_id=instruction.node_id,
                run_id=instruction.run_id,
                phase="phase3",
                is_successful=False,
                error="Phase 2 blueprint required in context",
            )

        category = "semantic"
        if instruction.targets:
            category = instruction.targets[0].repair_context.get("category", "semantic")

        state = Phase3ExecutionState(
            blueprint=blueprint,
            type_registry=TypeRegistry.from_entities(blueprint.data_relationships.entities),
            db_schema=contract.db_schema,
            api_contract=contract.api_contract,
            ui_schema=contract.ui_schema,
            rbac_contract=contract.rbac_contract,
            workflow_contract=contract.workflow_contract,
            event_contract=contract.event_contract,
            runtime_metadata=contract.runtime_metadata,
            cross_contract_graph=contract.cross_contract_dependency_graph,
        )

        passes = ["canonical_types"] + _PASS_MAP.get(category, ["db_schema", "api_contract", "contract_graph"])
        seen: set[str] = set()
        for p in passes:
            if p not in seen:
                seen.add(p)
                await self._run(state, p)

        new_spec = self._builder.build(state)
        new_spec.run_id = contract.run_id
        new_spec.contract_id = contract.contract_id

        return RepairResult(
            instruction_id=instruction.node_id,
            run_id=instruction.run_id,
            phase="phase3",
            is_successful=True,
            repaired_node_ids=instruction.target_node_ids(),
            patched_values={"__full_app_spec__": new_spec.model_dump(mode="json")},
            strategy_used=RepairStrategy.REPHRASE,
        )
