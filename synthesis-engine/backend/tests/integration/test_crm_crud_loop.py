"""Integration: CRM scenario end-to-end CRUD via RuntimeAssembly."""

from __future__ import annotations

import asyncio

import pytest

from core.contracts.base import UserPrompt
from orchestration.engine import SynthesisEngine
from phase1.bootstrap import register_phase1
from phase2.bootstrap import register_phase2
from phase3.bootstrap import register_phase3
from phase4.bootstrap import register_phase4
from runtime.assembly import build_assembly


@pytest.fixture
def engine() -> SynthesisEngine:
    eng = SynthesisEngine()
    register_phase1(eng.registry)
    register_phase2(eng.registry)
    register_phase3(eng.registry)
    register_phase4(eng.registry)
    return eng


def test_crm_contact_crud_loop(engine: SynthesisEngine) -> None:
    async def _run():
        from orchestration.context import OrchestrationContext

        prompt = UserPrompt(
            raw_text=(
                "Build a B2B CRM with customers, contacts, deals, RBAC, "
                "and premium analytics gating."
            ),
        )
        ctx = OrchestrationContext(run_id=prompt.run_id, user_prompt=prompt)
        ir = await engine.registry.get_phase("phase1").execute(prompt, ctx)
        ctx.set_phase_output("phase1", ir)
        bp = await engine.registry.get_phase("phase2").execute(ir, ctx)
        ctx.set_phase_output("phase2", bp)
        spec = await engine.registry.get_phase("phase3").execute(bp, ctx)
        ctx.set_phase_output("phase3", spec)
        graph = await engine.registry.get_phase("phase4").execute(spec, ctx)
        ctx.set_phase_output("phase4", graph)

        assembly = build_assembly(spec, run_id=str(spec.run_id))
        api = assembly.api
        base = spec.api_contract.base_path.rstrip("/")

        contact_list = next(
            (
                e
                for e in spec.api_contract.endpoints
                if e.entity_context == "Contact"
                and (e.method.value if hasattr(e.method, "value") else str(e.method)) == "GET"
                and "{" not in e.path
            ),
            None,
        )
        contact_create = next(
            (
                e
                for e in spec.api_contract.endpoints
                if e.entity_context == "Contact"
                and (e.method.value if hasattr(e.method, "value") else str(e.method)) == "POST"
            ),
            None,
        )
        assert contact_list is not None, "CRM must expose Contact list endpoint"
        assert contact_create is not None, "CRM must expose Contact create endpoint"

        created = api.handle(
            "POST",
            contact_create.path,
            {"name": "Integration Contact", "email": "crud@test.com"},
            role="admin",
        )
        assert created.get("status") == "ok"
        data = created.get("data", {})
        assert data.get("name") == "Integration Contact"

        listed = api.handle("GET", contact_list.path, role="admin")
        items = listed.get("items") or listed.get("data", {}).get("items", [])
        assert any(r.get("email") == "crud@test.com" for r in items)

        contact_get = next(
            (
                e
                for e in spec.api_contract.endpoints
                if e.entity_context == "Contact"
                and (e.method.value if hasattr(e.method, "value") else str(e.method)) == "GET"
                and "{" in e.path
            ),
            None,
        )
        if contact_get and data.get("id"):
            get_path = contact_get.path
            for param in ("id", "contact_id", "record_id"):
                token = "{" + param + "}"
                if token in get_path:
                    get_path = get_path.replace(token, str(data["id"]))
                    break
            one = api.handle("GET", get_path, role="admin")
            assert one.get("data", {}).get("id") == data.get("id")

        contact_put = next(
            (
                e
                for e in spec.api_contract.endpoints
                if e.entity_context == "Contact"
                and (e.method.value if hasattr(e.method, "value") else str(e.method)) in ("PUT", "PATCH")
                and "{" in e.path
            ),
            None,
        )
        if contact_put and data.get("id"):
            path = contact_put.path
            for param in ("id", "contact_id", "record_id"):
                token = "{" + param + "}"
                if token in path:
                    path = path.replace(token, str(data["id"]))
                    break
            updated = api.handle(
                "PUT" if contact_put.method.value == "PUT" else "PATCH",
                path,
                {"name": "Updated Contact"},
                role="admin",
            )
            assert updated.get("data", {}).get("name") == "Updated Contact"

        assert assembly.db.list_tables()
        list_path = contact_list.path
        if not list_path.startswith(base):
            list_path = f"{base.rstrip('/')}{list_path}"
        assert "contacts" in list_path

    asyncio.run(_run())
