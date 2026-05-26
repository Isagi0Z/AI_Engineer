"""
phase1.ontology.retriever
==========================
Ontology-guided context retrieval (rule-based stub; FAISS-ready).
"""

from __future__ import annotations

from phase1.state import OntologyContextPack, Phase1ExecutionState

_ONTOLOGY_GLOSSARY = {
    "crm": {
        "lead": "Prospective customer before qualification",
        "opportunity": "Qualified sales deal in progress",
        "contact": "Person associated with an account",
    },
    "ecommerce": {
        "cart": "Temporary collection of products before checkout",
        "sku": "Stock keeping unit identifier",
    },
    "saas": {
        "tenant": "Isolated customer organization in multi-tenant SaaS",
        "subscription": "Recurring billing agreement",
    },
}


class OntologyRetriever:
    async def retrieve(self, state: Phase1ExecutionState) -> Phase1ExecutionState:
        domain = "custom"
        if state.classification:
            domain = state.classification.primary_domain
        glossary = dict(_ONTOLOGY_GLOSSARY.get(domain, {}))
        entries = [
            {"term": k, "definition": v, "domain": domain}
            for k, v in glossary.items()
        ]
        state.ontology = OntologyContextPack(entries=entries, glossary=glossary)
        return state
