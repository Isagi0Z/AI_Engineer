"""
prompts
=======
Layered prompt architecture for the AI-native software synthesis engine.

Layers (compiler pass analogy):
    global → orchestrator → phase → agent | validator | repair | runtime

Public API:
    PromptLoader, PromptRegistry, PromptCompositionEngine, PromptContextManager
"""

from .base import BasePromptTemplate
from .composition import PromptCompositionEngine
from .context_manager import PromptContextManager
from .loader import PromptLoader
from .registry import PromptRegistry
from .types import ComposedPrompt, OutputMode, PromptLayer, PromptMetadata, PromptRole

__all__ = [
    "BasePromptTemplate",
    "ComposedPrompt",
    "OutputMode",
    "PromptCompositionEngine",
    "PromptContextManager",
    "PromptLayer",
    "PromptLoader",
    "PromptMetadata",
    "PromptRegistry",
    "PromptRole",
]


def create_default_registry(load_disk: bool = True) -> PromptRegistry:
    """Factory: registry with all on-disk templates loaded."""
    reg = PromptRegistry()
    if load_disk:
        reg.load_from_disk()
    return reg
