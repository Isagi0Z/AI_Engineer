"""
runtime.api.models
==================
Typed runtime metadata for dynamic FastAPI route compilation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.contracts.phase3_contracts import APIContract, CompiledEndpoint


@dataclass(frozen=True)
class CompiledRoute:
    endpoint_id: str
    method: str
    path: str
    full_path: str
    endpoint: CompiledEndpoint
    handler_name: str
    tags: Tuple[str, ...] = ()


@dataclass(frozen=True)
class RouteCompileResult:
    contract: APIContract
    base_path: str
    routes: Tuple[CompiledRoute, ...]
    route_by_id: Dict[str, CompiledRoute]
    route_by_key: Dict[Tuple[str, str], CompiledRoute]


@dataclass(frozen=True)
class APIValidationIssue:
    code: str
    message: str
    endpoint_id: Optional[str] = None
    blocking: bool = True


@dataclass
class APIValidationResult:
    passed: bool
    issues: List[APIValidationIssue] = field(default_factory=list)


@dataclass
class RegisteredRouteMeta:
    endpoint_id: str
    method: str
    path: str
    route_name: str
    api_route_index: Optional[int] = None
