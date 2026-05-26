"""
prompts.types
=============
Typed metadata for the layered prompt architecture.

Each prompt is a compiler pass with a constrained cognitive scope.
Metadata drives composition, context injection, and LLM parameters.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class PromptLayer(str, Enum):
    """Seven isolation layers — analogous to compiler pass kinds."""
    GLOBAL       = "global"
    ORCHESTRATOR = "orchestrator"
    PHASE        = "phase"
    AGENT        = "agent"
    VALIDATOR    = "validator"
    REPAIR       = "repair"
    RUNTIME      = "runtime"


class PromptRole(str, Enum):
    """What the prompt unit is allowed to do (enforced at composition time)."""
    SYSTEM       = "system"        # invariant constraints only
    DISPATCH     = "dispatch"      # routing / sequencing (orchestrator)
    GENERATE     = "generate"      # produce synthesis artifacts
    VALIDATE     = "validate"      # audit only — never mutate IR
    REPAIR       = "repair"        # patch subgraph only
    EXECUTE      = "execute"       # runtime interpretation guidance


class OutputMode(str, Enum):
    """How the LLM must return results."""
    STRUCTURED_JSON = "structured_json"   # Pydantic-bound JSON (default)
    DIAGNOSTIC_LIST = "diagnostic_list"   # ValidationReport-shaped output
    PATCH_DELTA     = "patch_delta"       # RepairResult-shaped partial update
    NONE            = "none"              # orchestrator meta — no LLM call


class PromptMetadata(BaseModel):
    """
    Frontmatter schema for every .prompt.txt / .txt template.

    prompt_id uses dot notation: layer.phase.unit
    e.g. phase1.agents.entity_extract
    """
    prompt_id:           str
    layer:               PromptLayer
    role:                PromptRole
    phase:               Optional[str] = None
    version:             str           = "1.0.0"
    temperature:         float         = Field(default=0.1, ge=0.0, le=1.0)
    output_mode:         OutputMode    = OutputMode.STRUCTURED_JSON
    output_schema:       Optional[str] = None   # Pydantic model class name
    description:         str           = ""

    # Cognitive scope — what this pass may and may not do
    allowed_actions:     List[str]     = Field(default_factory=list)
    forbidden_actions:   List[str]     = Field(default_factory=list)

    # Selective context — only these slots may be injected (reduces hallucination)
    context_slots:       List[str]     = Field(default_factory=list)
    required_slots:      List[str]     = Field(default_factory=list)

    # Composition — which lower layers to prepend automatically
    composes_with:       List[str]     = Field(
        default_factory=list,
        description="Explicit additional prompt_ids to include. "
                    "Composition engine also applies layer rules.",
    )

    # Future MCP / tool orchestration hooks
    mcp_compatible:      bool          = True
    mcp_tool_slots:      List[str]     = Field(
        default_factory=list,
        description="Named slots where MCP tool results may be injected later.",
    )
    tool_affinity:       List[str]     = Field(
        default_factory=list,
        description="Suggested external tools (ontology, filesystem, etc.).",
    )

    tags:                Dict[str, str] = Field(default_factory=dict)


class ComposedPrompt(BaseModel):
    """Final rendered prompt ready for the LLM gateway."""
    prompt_id:           str
    system_messages:     List[str]       = Field(default_factory=list)
    user_message:        str             = ""
    metadata:            PromptMetadata
    injected_context:    Dict[str, Any]  = Field(default_factory=dict)
    composition_chain:   List[str]       = Field(
        default_factory=list,
        description="Ordered list of prompt_ids that were composed.",
    )
    effective_temperature: float         = 0.1

    def to_messages(self) -> List[Dict[str, str]]:
        """OpenAI-style message list for structured output calls."""
        messages: List[Dict[str, str]] = []
        for block in self.system_messages:
            messages.append({"role": "system", "content": block})
        if self.user_message.strip():
            messages.append({"role": "user", "content": self.user_message})
        return messages
