"""
core.dag.checkpoint
====================
CheckpointManager — saves and restores DAG execution state.

Enables:
- Crash recovery: resume from the last successful phase
- Partial re-synthesis: skip phases that succeeded, re-run failed ones
- Audit replay: replay any historical synthesis run step by step
- A/B testing: run two variations from the same Phase 1 checkpoint

Storage backend: SQLite (initial), pluggable via ICheckpointStore interface.

Compiler analogy:
    CheckpointManager ≈ ccache / sccache — the incremental compilation
    cache. It stores the output of each compilation step keyed by a
    content hash of the inputs, enabling instant cache hits on re-builds.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class CheckpointEntry(BaseModel):
    """A single checkpoint record — one phase's output at a point in time."""
    checkpoint_id:  UUID     = Field(default_factory=uuid4)
    run_id:         UUID
    phase_id:       str
    contract_type:  str                    # class name of the serialized contract
    contract_data:  str                    # JSON-serialized PhaseContract
    created_at:     datetime               = Field(default_factory=lambda: datetime.now(timezone.utc))
    input_checksum: Optional[str]          = None   # SHA-256 of input contract (for cache hits)
    is_latest:      bool                   = True


class CheckpointIndex(BaseModel):
    """Index of all checkpoints for a run, ordered newest-first."""
    run_id:      UUID
    entries:     List[CheckpointEntry]     = Field(default_factory=list)
    latest_phase: Optional[str]            = None

    def latest_for_phase(self, phase_id: str) -> Optional[CheckpointEntry]:
        return next(
            (e for e in reversed(self.entries) if e.phase_id == phase_id),
            None
        )

    def all_phase_ids(self) -> List[str]:
        return list({e.phase_id for e in self.entries})


class CheckpointManager:
    """
    Manages saving and restoring synthesis run checkpoints.

    Currently uses an in-memory store (for the skeleton).
    Production implementation replaces _store with SQLite writes.

    Usage:
        manager = CheckpointManager()
        cp_id = await manager.save(run_id, "phase1", contract)
        contract = await manager.load(cp_id)
    """

    def __init__(self) -> None:
        # In-memory store: checkpoint_id → CheckpointEntry
        self._store: Dict[UUID, CheckpointEntry] = {}
        # Run index: run_id → CheckpointIndex
        self._index: Dict[UUID, CheckpointIndex] = {}

    async def save(
        self,
        run_id: UUID,
        phase_id: str,
        contract: Any,
        input_checksum: Optional[str] = None,
    ) -> UUID:
        """
        Serialize and save a phase contract as a checkpoint.
        Returns the checkpoint_id for later retrieval.
        """
        contract_data = contract.model_dump_json() if hasattr(contract, "model_dump_json") else json.dumps(str(contract))
        contract_type = type(contract).__name__

        entry = CheckpointEntry(
            run_id=run_id,
            phase_id=phase_id,
            contract_type=contract_type,
            contract_data=contract_data,
            input_checksum=input_checksum,
        )

        self._store[entry.checkpoint_id] = entry

        if run_id not in self._index:
            self._index[run_id] = CheckpointIndex(run_id=run_id)
        self._index[run_id].entries.append(entry)
        self._index[run_id].latest_phase = phase_id

        return entry.checkpoint_id

    async def load(self, checkpoint_id: UUID) -> Optional[CheckpointEntry]:
        """Load a checkpoint entry by ID. Returns None if not found."""
        return self._store.get(checkpoint_id)

    async def load_latest_for_phase(self, run_id: UUID, phase_id: str) -> Optional[CheckpointEntry]:
        """Load the most recent checkpoint for a specific run + phase."""
        index = self._index.get(run_id)
        if not index:
            return None
        return index.latest_for_phase(phase_id)

    async def list_for_run(self, run_id: UUID) -> List[CheckpointEntry]:
        """Return all checkpoints for a run, oldest first."""
        index = self._index.get(run_id)
        return index.entries if index else []

    async def delete(self, checkpoint_id: UUID) -> None:
        entry = self._store.pop(checkpoint_id, None)
        if entry:
            index = self._index.get(entry.run_id)
            if index:
                index.entries = [e for e in index.entries if e.checkpoint_id != checkpoint_id]

    async def has_cache_hit(self, phase_id: str, input_checksum: str) -> Optional[CheckpointEntry]:
        """
        Check if any checkpoint exists for this phase with the same input checksum.
        If found, the phase can be skipped (cache hit).

        Compiler analogy: ccache lookup — if the source hash matches a
        cached object file, skip compilation and use the cache.
        """
        for entry in self._store.values():
            if entry.phase_id == phase_id and entry.input_checksum == input_checksum:
                return entry
        return None
