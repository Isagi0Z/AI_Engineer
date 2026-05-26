"""
core.llm.structured
===================
Structured output parsing — bind LLM JSON to Pydantic models.
"""

from __future__ import annotations

import json
import re
from typing import Any, Type, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


def extract_json_payload(text: str) -> Any:
    """Extract JSON object/array from raw LLM text."""
    text = text.strip()
    if not text:
        raise ValueError("Empty LLM response")

    fence = _JSON_FENCE_RE.search(text)
    if fence:
        text = fence.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = min(
            (i for i in (text.find("{"), text.find("[")) if i >= 0),
            default=-1,
        )
        if start < 0:
            raise
        decoder = json.JSONDecoder()
        obj, _ = decoder.raw_decode(text[start:])
        return obj


def parse_structured(text: str, model: Type[T]) -> T:
    """Parse LLM text into a Pydantic model instance."""
    payload = extract_json_payload(text)
    if isinstance(payload, dict):
        return model.model_validate(payload)
    raise ValueError(f"Expected JSON object for {model.__name__}, got {type(payload)}")
