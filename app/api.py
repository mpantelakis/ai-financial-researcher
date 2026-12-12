import logging
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from app.tools.file_tools import create_mcp_client, get_file_tools
from app.workflow.graph import build_workflow
from app.workflow.state import FinancialResearchState

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    mcp_client = create_mcp_client()
    async with mcp_client.session("filesystem") as session:
        file_tools = await get_file_tools(session)
        app.state.workflow = await build_workflow(file_tools)
        yield


app = FastAPI(
    title="Financial Research API",
    version="1.0.0",
    lifespan=lifespan,
)


class ResearchRequest(BaseModel):
    company_name: str = Field(min_length=1)
    ticker: str = Field(default="PRIVATE")
    research_period: str = Field(
        default="2022–2025, using the latest available annual reports"
    )


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/research")
async def research(request: ResearchRequest, app_request: Request):
    request_id = str(uuid4())
    logger.info(
        "Research request received request_id=%s company=%s ticker=%s",
        request_id,
        request.company_name,
        request.ticker,
    )
    try:
        company_input: FinancialResearchState = {
            "company_name": request.company_name,
            "ticker": request.ticker,
            "research_period": request.research_period,
            "request_id": request_id,
        }

        result = await app_request.app.state.workflow.ainvoke(company_input)
        audit_passed = bool(result.get("audit_passed"))

        logger.info(
            "Research request completed request_id=%s audit_passed=%s "
            "report_filename=%s revision_count=%s",
            request_id,
            audit_passed,
            result.get("report_filename"),
            result.get("revision_count", 0),
        )

        return {
            "status": (
                "completed" if audit_passed else "completed_with_audit_failure"
            ),
            "audit_passed": audit_passed,
            "report_filename": result.get("report_filename"),
            "revision_count": result.get("revision_count", 0),
        }

    except Exception as exc:
        logger.exception(
            "Research execution failed request_id=%s company=%s ticker=%s",
            request_id,
            request.company_name,
            request.ticker,
        )
        raise HTTPException(
            status_code=500,
            detail="Research execution failed.",
        ) from exc
