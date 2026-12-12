import logging
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException

from microservices.orchestrator.graph import build_workflow
from microservices.orchestrator.state import FinancialResearchState
from microservices.shared.schemas import ResearchRequest

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Financial Research Orchestrator",
    version="1.0.0",
)


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/research")
async def research(request: ResearchRequest):
    request_id = str(uuid4())
    logger.info(
        "Research request received request_id=%s company=%s ticker=%s",
        request_id,
        request.company_name,
        request.ticker,
    )

    initial_state: FinancialResearchState = {
        "company_name": request.company_name,
        "ticker": request.ticker,
        "research_period": request.research_period,
        "request_id": request_id,
        "research_findings": "",
        "report_filename": "",
        "audit_passed": False,
        "audit_feedback": "",
        "revision_count": 0,
    }

    try:
        workflow = build_workflow()
        result = await workflow.ainvoke(initial_state)

        audit_passed = bool(result["audit_passed"])

        logger.info(
            "Research request completed request_id=%s audit_passed=%s "
            "report_filename=%s revision_count=%s",
            request_id,
            audit_passed,
            result["report_filename"],
            result["revision_count"],
        )

        return {
            "status": (
                "completed" if audit_passed else "completed_with_audit_failure"
            ),
            "audit_passed": audit_passed,
            "report_filename": result["report_filename"],
            "revision_count": result["revision_count"],
        }

    except httpx.HTTPError as exc:
        logger.exception(
            "Agent service communication failed request_id=%s company=%s ticker=%s",
            request_id,
            request.company_name,
            request.ticker,
        )
        raise HTTPException(
            status_code=502,
            detail="Communication with an agent service failed.",
        ) from exc

    except Exception as exc:
        logger.exception(
            "Research workflow execution failed request_id=%s company=%s ticker=%s",
            request_id,
            request.company_name,
            request.ticker,
        )
        raise HTTPException(
            status_code=500,
            detail="Research workflow execution failed.",
        ) from exc
