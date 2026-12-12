import os

import httpx

from microservices.orchestrator.state import FinancialResearchState

RESEARCHER_URL = os.getenv(
    "RESEARCHER_URL",
    "http://localhost:8001",
)
ANALYST_URL = os.getenv(
    "ANALYST_URL",
    "http://localhost:8002",
)
AUDITOR_URL = os.getenv(
    "AUDITOR_URL",
    "http://localhost:8003",
)


try:
    MAX_REVISIONS = int(os.getenv("MAX_REVISIONS", "1"))
    if MAX_REVISIONS < 1:
        MAX_REVISIONS = 2
except ValueError:
    MAX_REVISIONS = 2


async def researcher_node(
    state: FinancialResearchState,
) -> dict:

    payload = {
        "company_name": state["company_name"],
        "ticker": state["ticker"],
        "research_period": state["research_period"],
    }

    async with httpx.AsyncClient(timeout=300.0) as client:
        response = await client.post(
            f"{RESEARCHER_URL}/research",
            json=payload,
        )

        response.raise_for_status()

        result = response.json()

    return {
        "research_findings": result["research_findings"],
    }


async def analyst_node(
    state: FinancialResearchState,
) -> dict:
    audit_feedback = state.get("audit_feedback", "")
    payload = {
        "company_name": state["company_name"],
        "ticker": state["ticker"],
        "research_findings": state["research_findings"],
        "audit_feedback": audit_feedback,
    }

    async with httpx.AsyncClient(timeout=300.0) as client:
        response = await client.post(
            f"{ANALYST_URL}/analyze",
            json=payload,
        )

        response.raise_for_status()

        result = response.json()

    revision_count = state["revision_count"]
    if audit_feedback:
        revision_count += 1

    return {
        "report_filename": result["report_filename"],
        "revision_count": revision_count,
    }


async def auditor_node(
    state: FinancialResearchState,
) -> dict:
    payload = {
        "company_name": state["company_name"],
        "ticker": state["ticker"],
        "research_findings": state["research_findings"],
        "report_filename": state["report_filename"],
    }

    async with httpx.AsyncClient(timeout=300.0) as client:
        response = await client.post(
            f"{AUDITOR_URL}/audit",
            json=payload,
        )

        response.raise_for_status()

        result = response.json()

    return {
        "audit_passed": result["audit_passed"],
        "audit_feedback": result["audit_feedback"],
    }
