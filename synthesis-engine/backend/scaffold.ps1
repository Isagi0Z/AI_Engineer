
# scaffold.ps1 - Creates all backend folders and placeholder .py files

$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function New-Placeholder {
    param([string]$Path, [string]$Doc)
    $dir = Split-Path -Parent $Path
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    Set-Content -Path $Path -Value "# $Doc`n" -Encoding UTF8
}

# ── CORE / F1 – Typed Contract System ──────────────────────────────────────
New-Placeholder "$root\core\contracts\__init__.py"          "Package: core.contracts"
New-Placeholder "$root\core\contracts\base.py"              "Base contract models: PhaseInput, PhaseOutput, ExecutionContext"
New-Placeholder "$root\core\contracts\primitives.py"        "Shared primitives: Entity, Field, Workflow, Role, Permission, Event"
New-Placeholder "$root\core\contracts\phase1_contracts.py"  "Phase 1 contracts: UserPrompt to ValidatedSemanticIR"
New-Placeholder "$root\core\contracts\phase2_contracts.py"  "Phase 2 contracts: ValidatedSemanticIR to ExecutableSystemBlueprint"
New-Placeholder "$root\core\contracts\phase3_contracts.py"  "Phase 3 contracts: ExecutableSystemBlueprint to ExecutableAppSpec"
New-Placeholder "$root\core\contracts\phase4_contracts.py"  "Phase 4 contracts: ExecutableAppSpec to LiveApplicationManifest"
New-Placeholder "$root\core\contracts\agent_contracts.py"   "Multi-agent output contracts: EntityAgentOutput, FeatureAgentOutput, etc."
New-Placeholder "$root\core\contracts\repair_contracts.py"  "Repair contracts: RepairRequest, RepairResult, SubgraphPatch"

# ── CORE / F2 – DAG Execution Engine ───────────────────────────────────────
New-Placeholder "$root\core\dag\__init__.py"       "Package: core.dag"
New-Placeholder "$root\core\dag\node.py"           "DAGNode: typed execution unit with inputs, outputs, dependencies"
New-Placeholder "$root\core\dag\graph.py"          "ExecutionGraph: DAG construction, topological sort, subgraph extraction"
New-Placeholder "$root\core\dag\scheduler.py"      "DAGScheduler: phase-aware node scheduling and parallelism control"
New-Placeholder "$root\core\dag\executor.py"       "DAGExecutor: async node execution, retry logic, result collection"
New-Placeholder "$root\core\dag\context.py"        "ExecutionContext: shared mutable state threaded through the DAG"
New-Placeholder "$root\core\dag\checkpoint.py"     "CheckpointManager: save and restore DAG execution state"

# ── CORE / F3 – Observability Bus ──────────────────────────────────────────
New-Placeholder "$root\core\observability\__init__.py" "Package: core.observability"
New-Placeholder "$root\core\observability\metrics.py"  "MetricsBus: latency, token usage, retry count, failure rate per node"
New-Placeholder "$root\core\observability\logger.py"   "StructuredLogger: JSON-structured log emission per phase and node"
New-Placeholder "$root\core\observability\tracer.py"   "ExecutionTracer: trace execution paths through the DAG"
New-Placeholder "$root\core\observability\events.py"   "ObservabilityEvents: typed event schema for all observable actions"

# ── CORE / F4 – LLM Gateway ────────────────────────────────────────────────
New-Placeholder "$root\core\llm\__init__.py"         "Package: core.llm"
New-Placeholder "$root\core\llm\gateway.py"          "LLMGateway: unified interface for all LLM calls in the system"
New-Placeholder "$root\core\llm\structured.py"       "StructuredOutputParser: Pydantic-bound JSON mode output parser"
New-Placeholder "$root\core\llm\retry.py"            "LLMRetryPolicy: exponential backoff and failure classification"
New-Placeholder "$root\core\llm\token_tracker.py"    "TokenTracker: per-call token usage accounting"
New-Placeholder "$root\core\llm\prompt_renderer.py"  "PromptRenderer: loads and renders prompt templates with context"

# ── CORE / F5 – Validation Framework ──────────────────────────────────────
New-Placeholder "$root\core\validation\__init__.py"       "Package: core.validation"
New-Placeholder "$root\core\validation\base_validator.py" "BaseValidator: abstract validator contract all validators must implement"
New-Placeholder "$root\core\validation\structural.py"     "StructuralValidator: schema shape, required fields, type correctness"
New-Placeholder "$root\core\validation\semantic.py"       "SemanticValidator: meaning-level consistency and ontology alignment"
New-Placeholder "$root\core\validation\dependency.py"     "DependencyValidator: cross-node and cross-contract dependency completeness"
New-Placeholder "$root\core\validation\runtime.py"        "RuntimeValidator: executability and runtime constraint checks"
New-Placeholder "$root\core\validation\result.py"         "ValidationResult: typed result model with violation list and severity"

# ── CORE / F6 – Repair Orchestrator ───────────────────────────────────────
New-Placeholder "$root\core\repair\__init__.py"      "Package: core.repair"
New-Placeholder "$root\core\repair\orchestrator.py"  "RepairOrchestrator: detects failure scope and dispatches repair agents"
New-Placeholder "$root\core\repair\isolator.py"      "SubgraphIsolator: identifies minimal affected subgraph for repair"
New-Placeholder "$root\core\repair\patcher.py"       "ContractPatcher: applies repair result back to the execution graph"
New-Placeholder "$root\core\repair\strategies.py"    "RepairStrategies: retry, rephrase, decompose, escalate"

# ── PHASE 1 – Semantic Understanding Engine ────────────────────────────────
New-Placeholder "$root\phase1\__init__.py"  "Package: phase1 - Semantic Understanding Engine"
New-Placeholder "$root\phase1\pipeline.py"  "Phase1Pipeline: orchestrates all Phase 1 subsystems via DAG"

New-Placeholder "$root\phase1\preprocessing\__init__.py"      "Package: phase1.preprocessing"
New-Placeholder "$root\phase1\preprocessing\preprocessor.py"  "CognitivePreprocessor: normalize, clean, tokenize raw user prompt"
New-Placeholder "$root\phase1\preprocessing\canonicalizer.py" "SemanticCanonicalizer: resolve synonyms, collapse ambiguities"

New-Placeholder "$root\phase1\classification\__init__.py"    "Package: phase1.classification"
New-Placeholder "$root\phase1\classification\classifier.py"  "IntentDomainClassifier: map intent to domain taxonomy"

New-Placeholder "$root\phase1\ontology\__init__.py"   "Package: phase1.ontology"
New-Placeholder "$root\phase1\ontology\retriever.py"  "OntologyRetriever: FAISS-based vector search over domain ontology corpus"
New-Placeholder "$root\phase1\ontology\index.py"      "OntologyIndex: build and manage domain knowledge FAISS index"
New-Placeholder "$root\phase1\ontology\schemas.py"    "OntologyEntry: typed schema for ontology nodes and relationships"

New-Placeholder "$root\phase1\planning\__init__.py"  "Package: phase1.planning"
New-Placeholder "$root\phase1\planning\planner.py"   "HierarchicalPlanner: decompose canonicalized intent into feature subtrees"

New-Placeholder "$root\phase1\agents\__init__.py"          "Package: phase1.agents"
New-Placeholder "$root\phase1\agents\base_agent.py"        "BaseSemanticAgent: abstract agent contract with typed input and output"
New-Placeholder "$root\phase1\agents\entity_agent.py"      "EntityAgent: extract entities, attributes, and relationships"
New-Placeholder "$root\phase1\agents\feature_agent.py"     "FeatureAgent: extract product features and capability requirements"
New-Placeholder "$root\phase1\agents\workflow_agent.py"    "WorkflowAgent: extract process flows and state transitions"
New-Placeholder "$root\phase1\agents\rbac_agent.py"        "RBACAgent: extract roles, actors, and permission boundaries"
New-Placeholder "$root\phase1\agents\constraint_agent.py"  "ConstraintAgent: extract business rules and invariants"
New-Placeholder "$root\phase1\agents\coordinator.py"       "AgentCoordinator: fan-out dispatch and merge agent outputs"

New-Placeholder "$root\phase1\graph\__init__.py"          "Package: phase1.graph"
New-Placeholder "$root\phase1\graph\dependency_graph.py"  "SemanticDependencyGraph: entity-feature-workflow DAG from agent outputs"
New-Placeholder "$root\phase1\graph\reconciler.py"        "CrossAgentReconciler: merge conflicts and resolve overlaps"

New-Placeholder "$root\phase1\ir\__init__.py"    "Package: phase1.ir"
New-Placeholder "$root\phase1\ir\builder.py"     "IRBuilder: construct ValidatedSemanticIR from reconciled semantic graph"
New-Placeholder "$root\phase1\ir\serializer.py"  "IRSerializer: serialize and deserialize IR for checkpointing"

New-Placeholder "$root\phase1\validators\__init__.py"            "Package: phase1.validators - validation only, no repair logic"
New-Placeholder "$root\phase1\validators\ir_validator.py"        "IRValidator: validate ValidatedSemanticIR structure and completeness"
New-Placeholder "$root\phase1\validators\semantic_validator.py"  "SemanticValidator: validate ontology alignment and semantic consistency"
New-Placeholder "$root\phase1\validators\assumption_engine.py"   "AssumptionEngine: infer and inject defaults for missing IR fields"

New-Placeholder "$root\phase1\repair\__init__.py"        "Package: phase1.repair - semantic repair only"
New-Placeholder "$root\phase1\repair\semantic_repair.py" "SemanticRepairAgent: isolate broken IR subgraph and selectively regenerate"

# ── PHASE 2 – Architectural Synthesis Engine ───────────────────────────────
New-Placeholder "$root\phase2\__init__.py"  "Package: phase2 - Architectural Synthesis Engine"
New-Placeholder "$root\phase2\pipeline.py"  "Phase2Pipeline: orchestrates all Phase 2 subsystems via DAG"

New-Placeholder "$root\phase2\reasoning\__init__.py"               "Package: phase2.reasoning"
New-Placeholder "$root\phase2\reasoning\architectural_reasoner.py" "ArchitecturalReasoningEngine: select architecture patterns"
New-Placeholder "$root\phase2\reasoning\domain_resolver.py"        "DomainArchitectureResolver: map domain semantics to architecture primitives"

New-Placeholder "$root\phase2\decomposition\__init__.py"            "Package: phase2.decomposition"
New-Placeholder "$root\phase2\decomposition\boundary_decomposer.py" "SystemBoundaryDecomposer: split system into bounded contexts"
New-Placeholder "$root\phase2\decomposition\capability_planner.py"  "CapabilityDependencyPlanner: build capability DAG"

New-Placeholder "$root\phase2\generators\__init__.py"            "Package: phase2.generators"
New-Placeholder "$root\phase2\generators\entity_synthesizer.py"  "AutonomousEntitySynthesizer: generate entity schemas from semantic graph"
New-Placeholder "$root\phase2\generators\workflow_generator.py"  "WorkflowStageflowGenerator: generate FSM and workflow graphs"
New-Placeholder "$root\phase2\generators\rbac_architect.py"      "RBACPolicyArchitect: define roles, permissions, resource guards"
New-Placeholder "$root\phase2\generators\api_topology.py"        "APITopologyConstructor: plan route structure and auth requirements"
New-Placeholder "$root\phase2\generators\data_relationship.py"   "DataRelationshipSynthesizer: entity relationships and FK semantics"
New-Placeholder "$root\phase2\generators\runtime_planner.py"     "RuntimeCompositionPlanner: decide interpreted vs compiled execution"

New-Placeholder "$root\phase2\graph\__init__.py"          "Package: phase2.graph"
New-Placeholder "$root\phase2\graph\consistency_graph.py" "CrossSystemConsistencyGraph: global constraint graph across all subsystems"

New-Placeholder "$root\phase2\validators\__init__.py"              "Package: phase2.validators - validation only"
New-Placeholder "$root\phase2\validators\blueprint_validator.py"   "BlueprintValidator: validate blueprint completeness and consistency"
New-Placeholder "$root\phase2\validators\rbac_validator.py"        "RBACValidator: validate role graph and permission completeness"
New-Placeholder "$root\phase2\validators\workflow_validator.py"    "WorkflowValidator: validate FSM reachability and deadlock detection"
New-Placeholder "$root\phase2\validators\api_validator.py"         "APIValidator: validate route uniqueness and method coverage"

New-Placeholder "$root\phase2\repair\__init__.py"   "Package: phase2.repair - architectural repair only"
New-Placeholder "$root\phase2\repair\replanner.py"  "ArchitecturalReplanner: isolate and replan broken blueprint subgraphs"

# ── PHASE 3 – Executable Schema Synthesis Engine ──────────────────────────
New-Placeholder "$root\phase3\__init__.py"  "Package: phase3 - Executable Schema Synthesis Engine"
New-Placeholder "$root\phase3\pipeline.py"  "Phase3Pipeline: orchestrates all Phase 3 subsystems via DAG"

New-Placeholder "$root\phase3\orchestrator\__init__.py"              "Package: phase3.orchestrator"
New-Placeholder "$root\phase3\orchestrator\contract_orchestrator.py" "ContractSynthesisOrchestrator: coordinate all generators via dependency graph"

New-Placeholder "$root\phase3\types\__init__.py"           "Package: phase3.types"
New-Placeholder "$root\phase3\types\canonical_resolver.py" "CanonicalTypeSystemResolver: resolve all types to shared canonical form"
New-Placeholder "$root\phase3\types\type_registry.py"      "TypeRegistry: global registry of all canonical types and their schemas"

New-Placeholder "$root\phase3\generators\__init__.py"             "Package: phase3.generators"
New-Placeholder "$root\phase3\generators\db_synthesizer.py"       "DBSchemaSynthesizer: generate SQLAlchemy models and SQL DDL"
New-Placeholder "$root\phase3\generators\api_synthesizer.py"      "APIContractSynthesizer: generate OpenAPI spec from API topology"
New-Placeholder "$root\phase3\generators\ui_synthesizer.py"       "UISchemaSynthesizer: generate component tree and field bindings"
New-Placeholder "$root\phase3\generators\rbac_synthesizer.py"     "RBACContractSynthesizer: generate policy objects and permission tables"
New-Placeholder "$root\phase3\generators\workflow_synthesizer.py" "WorkflowContractSynthesizer: generate executable FSM graphs"

New-Placeholder "$root\phase3\graph\__init__.py"                  "Package: phase3.graph"
New-Placeholder "$root\phase3\graph\contract_dependency_graph.py" "ContractDependencyGraph: validate all contracts reference consistent types"

New-Placeholder "$root\phase3\metadata\__init__.py"               "Package: phase3.metadata"
New-Placeholder "$root\phase3\metadata\runtime_metadata.py"       "RuntimeMetadataConstructor: build runtime registration records"
New-Placeholder "$root\phase3\metadata\event_state_contracts.py"  "EventStateContractLayer: event bus schema and state transition contracts"

New-Placeholder "$root\phase3\validators\__init__.py"                "Package: phase3.validators - validation only"
New-Placeholder "$root\phase3\validators\semantic_consistency.py"    "SemanticConsistencyEngine: cross-layer field and type consistency"
New-Placeholder "$root\phase3\validators\static_compiler.py"         "StaticValidationCompiler: structural and type-level validation pass"
New-Placeholder "$root\phase3\validators\contract_compatibility.py"  "ContractCompatibilityValidator: cross-contract type compatibility"

New-Placeholder "$root\phase3\repair\__init__.py"        "Package: phase3.repair - contract repair only"
New-Placeholder "$root\phase3\repair\contract_repair.py" "ContractRepairAgent: detect and selectively repair broken contracts"

# ── PHASE 4 – Runtime Compilation and Execution Engine ────────────────────
New-Placeholder "$root\phase4\__init__.py"  "Package: phase4 - Runtime Compilation and Execution Engine"
New-Placeholder "$root\phase4\pipeline.py"  "Phase4Pipeline: orchestrates all Phase 4 subsystems via DAG"

New-Placeholder "$root\phase4\compiler\__init__.py"         "Package: phase4.compiler"
New-Placeholder "$root\phase4\compiler\runtime_compiler.py" "RuntimeCompilationEngine: translate ExecutableAppSpec into runtime form"

New-Placeholder "$root\phase4\assembly\__init__.py"         "Package: phase4.assembly"
New-Placeholder "$root\phase4\assembly\assembly_planner.py" "DynamicRuntimeAssemblyPlanner: dependency-ordered module assembly"

New-Placeholder "$root\phase4\runtimes\__init__.py"           "Package: phase4.runtimes"
New-Placeholder "$root\phase4\runtimes\db_runtime.py"         "DBRuntime: dynamic SQLAlchemy model registration and DB initialization"
New-Placeholder "$root\phase4\runtimes\api_runtime.py"        "APIRuntime: dynamic FastAPI route mounting from API contract spec"
New-Placeholder "$root\phase4\runtimes\ui_runtime.py"         "UIRuntime: dynamic React component tree rendering from UI schema"
New-Placeholder "$root\phase4\runtimes\workflow_runtime.py"   "WorkflowRuntime: FSM execution engine and event trigger processing"
New-Placeholder "$root\phase4\runtimes\rbac_runtime.py"       "RBACRuntime: runtime permission enforcement middleware"

New-Placeholder "$root\phase4\graph\__init__.py"            "Package: phase4.graph"
New-Placeholder "$root\phase4\graph\execution_graph.py"     "UnifiedExecutionGraph: master runtime DAG tracking all dependencies"
New-Placeholder "$root\phase4\graph\dependency_resolver.py" "RuntimeDependencyResolver: load order and inter-runtime reference resolution"

New-Placeholder "$root\phase4\events\__init__.py"            "Package: phase4.events"
New-Placeholder "$root\phase4\events\event_orchestrator.py"  "EventStateOrchestrator: event bus and state machine lifecycle"
New-Placeholder "$root\phase4\events\event_bus.py"           "EventBus: typed event dispatch, subscription, and delivery"

New-Placeholder "$root\phase4\validators\__init__.py"           "Package: phase4.validators - runtime validation only"
New-Placeholder "$root\phase4\validators\runtime_validator.py"  "RuntimeValidator: live constraint checking and state consistency"

New-Placeholder "$root\phase4\repair\__init__.py"       "Package: phase4.repair - runtime repair only"
New-Placeholder "$root\phase4\repair\runtime_repair.py" "SelfHealingRuntimeEngine: detect runtime failures and hot-patch DAG nodes"
New-Placeholder "$root\phase4\repair\hot_patcher.py"    "HotPatcher: apply runtime patches without full system restart"

# ── ORCHESTRATION – Top-level pipeline orchestrator ────────────────────────
New-Placeholder "$root\orchestration\__init__.py"  "Package: orchestration"
New-Placeholder "$root\orchestration\engine.py"    "SynthesisEngine: main entry point wiring all 4 phases"
New-Placeholder "$root\orchestration\pipeline.py"  "MasterPipeline: full 4-phase DAG runner with boundary validation"
New-Placeholder "$root\orchestration\context.py"   "OrchestrationContext: shared execution context across all phases"
New-Placeholder "$root\orchestration\registry.py"  "PhaseRegistry: register and discover phases, validators, and repair agents"

# ── PROMPTS – Hierarchical prompt template library ─────────────────────────
New-Placeholder "$root\prompts\__init__.py" "Package: prompts"
New-Placeholder "$root\prompts\base.py"     "BasePromptTemplate: abstract template with variable injection"

New-Placeholder "$root\prompts\phase1\__init__.py"                         "Phase 1 prompt templates"
New-Placeholder "$root\prompts\phase1\preprocessing\normalize.txt"         "Prompt: normalize and clean raw user prompt"
New-Placeholder "$root\prompts\phase1\preprocessing\canonicalize.txt"      "Prompt: semantic canonicalization of normalized intent"
New-Placeholder "$root\prompts\phase1\classification\domain_classify.txt"  "Prompt: classify intent into domain taxonomy"
New-Placeholder "$root\prompts\phase1\ontology\retrieve.txt"               "Prompt: ontology-guided context retrieval"
New-Placeholder "$root\prompts\phase1\planning\decompose.txt"              "Prompt: hierarchical feature decomposition"
New-Placeholder "$root\prompts\phase1\agents\entity_extract.txt"           "Prompt: entity and attribute extraction"
New-Placeholder "$root\prompts\phase1\agents\feature_extract.txt"          "Prompt: feature and capability extraction"
New-Placeholder "$root\prompts\phase1\agents\workflow_extract.txt"         "Prompt: workflow and state transition extraction"
New-Placeholder "$root\prompts\phase1\agents\rbac_extract.txt"             "Prompt: role, actor, and permission extraction"
New-Placeholder "$root\prompts\phase1\agents\constraint_extract.txt"       "Prompt: business rule and constraint extraction"
New-Placeholder "$root\prompts\phase1\ir\build_ir.txt"                     "Prompt: construct canonical IR from reconciled semantic graph"
New-Placeholder "$root\prompts\phase1\repair\semantic_repair.txt"          "Prompt: repair broken semantic IR subgraph"

New-Placeholder "$root\prompts\phase2\__init__.py"                               "Phase 2 prompt templates"
New-Placeholder "$root\prompts\phase2\reasoning\architectural_reasoning.txt"     "Prompt: select architectural patterns from semantic IR"
New-Placeholder "$root\prompts\phase2\reasoning\domain_resolution.txt"           "Prompt: map domain to architecture primitives"
New-Placeholder "$root\prompts\phase2\decomposition\boundary_decompose.txt"      "Prompt: decompose into bounded contexts"
New-Placeholder "$root\prompts\phase2\decomposition\capability_plan.txt"         "Prompt: plan capability dependencies"
New-Placeholder "$root\prompts\phase2\generators\entity_synthesis.txt"           "Prompt: synthesize entity schemas"
New-Placeholder "$root\prompts\phase2\generators\workflow_generation.txt"        "Prompt: generate workflow and stateflow graphs"
New-Placeholder "$root\prompts\phase2\generators\rbac_architecture.txt"          "Prompt: design RBAC policy architecture"
New-Placeholder "$root\prompts\phase2\generators\api_topology.txt"               "Prompt: construct API topology"
New-Placeholder "$root\prompts\phase2\generators\data_relationships.txt"         "Prompt: synthesize data relationships"
New-Placeholder "$root\prompts\phase2\repair\architectural_replan.txt"           "Prompt: replan broken architectural subgraph"

New-Placeholder "$root\prompts\phase3\__init__.py"                               "Phase 3 prompt templates"
New-Placeholder "$root\prompts\phase3\generators\db_synthesis.txt"               "Prompt: synthesize DB schema from entity blueprint"
New-Placeholder "$root\prompts\phase3\generators\api_synthesis.txt"              "Prompt: synthesize OpenAPI contract from topology"
New-Placeholder "$root\prompts\phase3\generators\ui_synthesis.txt"               "Prompt: synthesize UI schema from entity and feature spec"
New-Placeholder "$root\prompts\phase3\generators\rbac_synthesis.txt"             "Prompt: synthesize RBAC contract from policy architecture"
New-Placeholder "$root\prompts\phase3\generators\workflow_synthesis.txt"         "Prompt: synthesize executable workflow contracts"
New-Placeholder "$root\prompts\phase3\repair\contract_repair.txt"                "Prompt: repair broken or inconsistent contract"

New-Placeholder "$root\prompts\phase4\__init__.py"                               "Phase 4 prompt templates"
New-Placeholder "$root\prompts\phase4\repair\runtime_repair.txt"                 "Prompt: generate hot-patch for runtime failure"

# ── API – FastAPI application layer ────────────────────────────────────────
New-Placeholder "$root\api\__init__.py"                  "Package: api"
New-Placeholder "$root\api\main.py"                      "FastAPI app entry point: mounts all routers and middleware"
New-Placeholder "$root\api\dependencies.py"              "FastAPI dependency injection: LLMGateway, DAGExecutor, ObservabilityBus"
New-Placeholder "$root\api\routes\__init__.py"           "Package: api.routes"
New-Placeholder "$root\api\routes\synthesis.py"          "Route: POST /synthesize - trigger full synthesis pipeline"
New-Placeholder "$root\api\routes\status.py"             "Route: GET /status/{run_id} - poll synthesis run status"
New-Placeholder "$root\api\routes\phase.py"              "Route: POST /phase/{n}/run - trigger individual phase execution"
New-Placeholder "$root\api\routes\runtime.py"            "Route: GET /runtime/{app_id} - query live runtime state"
New-Placeholder "$root\api\routes\repair.py"             "Route: POST /repair/{run_id} - trigger selective repair"
New-Placeholder "$root\api\routes\observability.py"      "Route: GET /metrics/{run_id} - retrieve observability data"
New-Placeholder "$root\api\middleware\__init__.py"        "Package: api.middleware"
New-Placeholder "$root\api\middleware\observability.py"  "ObservabilityMiddleware: attach trace ID, log request, emit metrics"
New-Placeholder "$root\api\middleware\error_handler.py"  "ErrorHandlerMiddleware: normalize all errors to structured API contracts"

# ── CONFIG ─────────────────────────────────────────────────────────────────
New-Placeholder "$root\config\__init__.py"         "Package: config"
New-Placeholder "$root\config\settings.py"         "Settings: Pydantic BaseSettings for all environment configuration"
New-Placeholder "$root\config\llm.py"              "LLMConfig: model names, temperature, max tokens, retry limits"
New-Placeholder "$root\config\phases.py"           "PhaseConfig: per-phase timeout, retry policy, validation strictness"
New-Placeholder "$root\config\observability.py"    "ObservabilityConfig: log level, metrics backend, trace sampling rate"

# ── TESTS ──────────────────────────────────────────────────────────────────
New-Placeholder "$root\tests\__init__.py"                         "Test suite root"
New-Placeholder "$root\tests\unit\__init__.py"                    "Unit tests"
New-Placeholder "$root\tests\unit\core\test_dag.py"               "Unit tests: DAG construction, topological sort, cycle detection"
New-Placeholder "$root\tests\unit\core\test_validation.py"        "Unit tests: structural and semantic validators"
New-Placeholder "$root\tests\unit\core\test_repair.py"            "Unit tests: subgraph isolation and repair orchestrator"
New-Placeholder "$root\tests\unit\phase1\test_preprocessor.py"    "Unit tests: cognitive preprocessor and canonicalizer"
New-Placeholder "$root\tests\unit\phase1\test_agents.py"          "Unit tests: each semantic extraction agent in isolation"
New-Placeholder "$root\tests\unit\phase1\test_ir_builder.py"      "Unit tests: IR construction from reconciled agent outputs"
New-Placeholder "$root\tests\unit\phase2\test_entity_synth.py"    "Unit tests: autonomous entity synthesizer"
New-Placeholder "$root\tests\unit\phase2\test_blueprint.py"       "Unit tests: blueprint validation and completeness checks"
New-Placeholder "$root\tests\unit\phase3\test_generators.py"      "Unit tests: all schema generators (DB, API, UI, RBAC, Workflow)"
New-Placeholder "$root\tests\unit\phase3\test_consistency.py"     "Unit tests: cross-contract consistency engine"
New-Placeholder "$root\tests\unit\phase4\test_runtimes.py"        "Unit tests: each runtime module in isolation"
New-Placeholder "$root\tests\unit\phase4\test_execution_graph.py" "Unit tests: unified execution graph and dependency resolver"
New-Placeholder "$root\tests\integration\__init__.py"             "Integration tests"
New-Placeholder "$root\tests\integration\test_phase1_pipeline.py" "Integration test: full Phase 1 pipeline"
New-Placeholder "$root\tests\integration\test_phase2_pipeline.py" "Integration test: full Phase 2 pipeline"
New-Placeholder "$root\tests\integration\test_phase3_pipeline.py" "Integration test: full Phase 3 pipeline"
New-Placeholder "$root\tests\integration\test_phase4_pipeline.py" "Integration test: full Phase 4 pipeline"
New-Placeholder "$root\tests\integration\test_full_pipeline.py"   "Integration test: end-to-end 4-phase synthesis pipeline"
New-Placeholder "$root\tests\contract\__init__.py"                "Contract tests"
New-Placeholder "$root\tests\contract\test_phase_boundaries.py"   "Contract tests: Pydantic model boundaries between all phases"
New-Placeholder "$root\tests\contract\test_type_system.py"        "Contract tests: canonical type system consistency"

# ── ROOT ───────────────────────────────────────────────────────────────────
New-Placeholder "$root\__init__.py"      "Backend root package"
New-Placeholder "$root\requirements.txt" "Python dependencies"
New-Placeholder "$root\pyproject.toml"   "Project metadata and build configuration"

Write-Host ""
Write-Host "Scaffold complete." -ForegroundColor Green
Write-Host "All folders and placeholder files created under: $root" -ForegroundColor Cyan
