"""
FastAPI entry — synthesis orchestration control plane.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import orchestration

app = FastAPI(
    title="Synthesis Engine Orchestration API",
    description=(
        "Orchestration APIs for the 4-phase synthesis pipeline. "
        "Integrates with DemoRunner; returns phase summaries, validation reports, "
        "repair events, runtime graph state, and metrics snapshots."
    ),
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(orchestration.router)

# Legacy /api aliases for dashboard proxy compatibility
app.include_router(orchestration.router, prefix="/api")
