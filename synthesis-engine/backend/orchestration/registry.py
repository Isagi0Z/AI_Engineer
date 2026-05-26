"""
orchestration.registry
=======================
PhaseRegistry — the central plugin registry for the synthesis engine.

The PhaseRegistry is the dependency injection container for all pluggable
components: phase executors, validators, and repair agents.

Design:
    NOTHING in the engine hard-imports phase implementations.
    Instead, each phase registers itself at startup. The engine queries
    the registry at runtime to get the right executor for each phase.

    This enables:
    - Adding a new phase without modifying the engine
    - Swapping validator implementations for testing (mock validators)
    - A/B testing different repair strategies
    - Future plugin loading from external packages
    - Future MCP tool registration in the same pattern

Compiler analogy:
    PhaseRegistry ≈ LLVM's PassRegistry / PassManager — the central
    registry where all compiler passes register themselves. The pass
    manager queries the registry to compose the compilation pipeline.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Type

from .interfaces import IPhaseExecutor, IRepairAgent, IValidator


class PhaseRegistry:
    """
    Central registry for all pluggable synthesis engine components.

    Thread-safe for reads (registrations happen at startup, before
    any concurrent execution begins).

    Registration pattern:
        registry = PhaseRegistry()
        registry.register_phase(Phase1Pipeline())
        registry.register_validator(IRValidator())
        registry.register_repair_agent(SemanticRepairAgent())

    Lookup pattern:
        executor = registry.get_phase("phase1")
        validators = registry.get_validators("phase1")
        repair_agent = registry.get_repair_agent("phase1", "semantic")
    """

    def __init__(self) -> None:
        # phase_id → IPhaseExecutor
        self._phases:       Dict[str, IPhaseExecutor]           = {}
        # phase_id → category → List[IValidator]
        self._validators:   Dict[str, Dict[str, List[IValidator]]] = {}
        # phase_id → category → IRepairAgent
        self._repair_agents: Dict[str, Dict[str, IRepairAgent]]  = {}
        # hook_id → IOrchestrationHook
        self._hooks:        Dict[str, Any]                       = {}

    # ── Phase Executor Registration ────────────────────────────────────────

    def register_phase(self, executor: IPhaseExecutor) -> None:
        """Register a phase executor. Overwrites any existing registration."""
        if executor.phase_id in self._phases:
            existing = self._phases[executor.phase_id]
            print(f"[PhaseRegistry] Warning: overwriting phase '{executor.phase_id}' "
                  f"({type(existing).__name__} → {type(executor).__name__})")
        self._phases[executor.phase_id] = executor

    def get_phase(self, phase_id: str) -> Optional[IPhaseExecutor]:
        """Return the registered executor for a phase, or None."""
        return self._phases.get(phase_id)

    def get_phase_or_raise(self, phase_id: str) -> IPhaseExecutor:
        executor = self._phases.get(phase_id)
        if executor is None:
            raise KeyError(
                f"No phase executor registered for '{phase_id}'. "
                f"Registered phases: {list(self._phases.keys())}"
            )
        return executor

    def registered_phases(self) -> List[str]:
        return list(self._phases.keys())

    # ── Validator Registration ─────────────────────────────────────────────

    def register_validator(self, validator: IValidator) -> None:
        """Register a validator under its phase_id and category."""
        phase = validator.phase_id
        category = validator.category
        if phase not in self._validators:
            self._validators[phase] = {}
        if category not in self._validators[phase]:
            self._validators[phase][category] = []
        self._validators[phase][category].append(validator)

    def get_validators(self, phase_id: str, category: Optional[str] = None) -> List[IValidator]:
        """
        Return validators for a phase. If category is None, return all
        validators for the phase across all categories.
        """
        phase_validators = self._validators.get(phase_id, {})
        if category:
            return phase_validators.get(category, [])
        # Return all validators for the phase
        all_validators: List[IValidator] = []
        for cat_validators in phase_validators.values():
            all_validators.extend(cat_validators)
        return all_validators

    def get_validator_categories(self, phase_id: str) -> List[str]:
        return list(self._validators.get(phase_id, {}).keys())

    # ── Repair Agent Registration ──────────────────────────────────────────

    def register_repair_agent(self, agent: IRepairAgent) -> None:
        """Register a repair agent under its phase_id and handled categories."""
        phase = agent.phase_id
        if phase not in self._repair_agents:
            self._repair_agents[phase] = {}
        for category in agent.handles_categories:
            if category in self._repair_agents[phase]:
                existing = self._repair_agents[phase][category]
                print(f"[PhaseRegistry] Warning: overwriting repair agent for "
                      f"'{phase}.{category}' ({type(existing).__name__} → {type(agent).__name__})")
            self._repair_agents[phase][category] = agent

    def get_repair_agent(self, phase_id: str, category: str) -> Optional[IRepairAgent]:
        """Return the repair agent for a specific phase and violation category."""
        return self._repair_agents.get(phase_id, {}).get(category)

    def get_all_repair_agents(self, phase_id: str) -> List[IRepairAgent]:
        """Return all repair agents registered for a phase."""
        return list(self._repair_agents.get(phase_id, {}).values())

    # ── Hook Registration ──────────────────────────────────────────────────

    def register_hook(self, hook: Any) -> None:
        """Register a lifecycle hook (IOrchestrationHook)."""
        self._hooks[hook.hook_id] = hook

    def get_hooks(self) -> List[Any]:
        return list(self._hooks.values())

    # ── Introspection ──────────────────────────────────────────────────────

    def describe(self) -> Dict[str, Any]:
        """Return a complete description of all registered components."""
        return {
            "phases": {
                pid: ex.describe()
                for pid, ex in self._phases.items()
            },
            "validators": {
                pid: {
                    cat: [v.describe() for v in validators]
                    for cat, validators in categories.items()
                }
                for pid, categories in self._validators.items()
            },
            "repair_agents": {
                pid: {
                    cat: agent.describe()
                    for cat, agent in agents.items()
                }
                for pid, agents in self._repair_agents.items()
            },
            "hooks": list(self._hooks.keys()),
        }

    def validate_completeness(self, required_phases: List[str]) -> List[str]:
        """
        Check that all required phases have registered executors.
        Returns a list of missing phase_ids.
        """
        return [p for p in required_phases if p not in self._phases]
