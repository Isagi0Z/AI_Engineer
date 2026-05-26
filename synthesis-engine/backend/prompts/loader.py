"""
prompts.loader
================
PromptLoader — filesystem loader with YAML frontmatter parsing.

Supports:
- *.prompt.txt (preferred, with --- frontmatter ---)
- *.txt (legacy scaffold paths, frontmatter optional)

Discovery walks the prompts package directory recursively.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import yaml

from .base import BasePromptTemplate
from .types import OutputMode, PromptLayer, PromptMetadata, PromptRole

_FRONTMATTER_RE = re.compile(
    r"^---\s*\r?\n(.*?)\r?\n---\s*\r?\n",
    re.DOTALL,
)


def _default_prompts_root() -> Path:
    return Path(__file__).resolve().parent


def _parse_frontmatter(raw: str) -> Tuple[Dict, str]:
    """Split YAML frontmatter and body. Returns ({}, full_text) if no frontmatter."""
    # Normalize CRLF so frontmatter regex and YAML parsing are consistent on Windows
    normalized = raw.replace("\r\n", "\n")
    match = _FRONTMATTER_RE.match(normalized)
    if not match:
        return {}, normalized.strip()
    meta = yaml.safe_load(match.group(1)) or {}
    body = normalized[match.end() :].strip()
    return meta, body


def _coerce_metadata(data: Dict, path: Path) -> PromptMetadata:
    """Build PromptMetadata from YAML dict with sensible defaults from path."""
    prompt_id = data.get("prompt_id")
    if not prompt_id:
        # Derive from relative path: phase1/agents/entity_extract.txt → phase1.agents.entity_extract
        rel = path.relative_to(_default_prompts_root())
        parts = list(rel.parts[:-1]) + [rel.stem]
        prompt_id = ".".join(p for p in parts if p not in ("prompts",))

    layer_str = data.get("layer", "phase")
    try:
        layer = PromptLayer(layer_str)
    except ValueError:
        layer = PromptLayer.PHASE

    role_str = data.get("role", "generate")
    try:
        role = PromptRole(role_str)
    except ValueError:
        role = PromptRole.GENERATE

    output_mode_str = data.get("output_mode", "structured_json")
    try:
        output_mode = OutputMode(output_mode_str)
    except ValueError:
        output_mode = OutputMode.STRUCTURED_JSON

    return PromptMetadata(
        prompt_id=prompt_id,
        layer=layer,
        role=role,
        phase=data.get("phase"),
        version=data.get("version", "1.0.0"),
        temperature=float(data.get("temperature", 0.1)),
        output_mode=output_mode,
        output_schema=data.get("output_schema"),
        description=data.get("description", ""),
        allowed_actions=list(data.get("allowed_actions", [])),
        forbidden_actions=list(data.get("forbidden_actions", [])),
        context_slots=list(data.get("context_slots", [])),
        required_slots=list(data.get("required_slots", [])),
        composes_with=list(data.get("composes_with", [])),
        mcp_compatible=bool(data.get("mcp_compatible", True)),
        mcp_tool_slots=list(data.get("mcp_tool_slots", [])),
        tool_affinity=list(data.get("tool_affinity", [])),
        tags=dict(data.get("tags", {})),
    )


class PromptLoader:
    """
    Loads prompt templates from disk into BasePromptTemplate instances.

    Usage:
        loader = PromptLoader()
        templates = loader.load_all()
        one = loader.load_file(path)
    """

    GLOB_PATTERNS = ("**/*.prompt.txt", "**/*.txt")

    def __init__(self, root: Optional[Union[str, Path]] = None) -> None:
        self.root = Path(root) if root else _default_prompts_root()

    def discover_paths(self) -> List[Path]:
        paths: List[Path] = []
        seen: set = set()
        for pattern in self.GLOB_PATTERNS:
            for p in sorted(self.root.glob(pattern)):
                if p.name.startswith("_"):
                    continue
                if p.suffix != ".txt":
                    continue
                # Skip Python-adjacent docs
                if p.name.endswith(".py"):
                    continue
                key = str(p.resolve())
                if key not in seen:
                    seen.add(key)
                    paths.append(p)
        return paths

    def load_file(self, path: Path) -> BasePromptTemplate:
        raw = path.read_text(encoding="utf-8-sig")  # strip UTF-8 BOM (Windows editors)
        meta_dict, body = _parse_frontmatter(raw)

        # Skip pure one-line scaffold placeholders
        if not meta_dict and body.startswith("# ") and len(body.splitlines()) <= 2:
            meta_dict = {"description": body.lstrip("# ").strip()}

        metadata = _coerce_metadata(meta_dict, path)
        return BasePromptTemplate(metadata=metadata, body=body, source_path=path)

    def load_all(self) -> Dict[str, BasePromptTemplate]:
        """Load every discoverable template keyed by prompt_id."""
        templates: Dict[str, BasePromptTemplate] = {}
        for path in self.discover_paths():
            try:
                tmpl = self.load_file(path)
                templates[tmpl.prompt_id] = tmpl
            except Exception as exc:
                raise RuntimeError(f"Failed to load prompt {path}: {exc}") from exc
        return templates
