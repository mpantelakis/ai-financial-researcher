import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from langchain_core.messages import AIMessage, ToolMessage

from microservices.analyst.agent import create_analyst_agent
from microservices.shared.config import REPORTS_DIR
from microservices.shared.schemas import AnalysisRequest, AnalysisResponse
from microservices.tools.file_tools import create_mcp_client, get_file_tools

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    mcp_client = create_mcp_client()
    async with mcp_client.session("filesystem") as session:
        app.state.file_tools = await get_file_tools(session)
        yield


app = FastAPI(
    title="Analyst Service",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/analyze", response_model=AnalysisResponse)
async def analyze(request: AnalysisRequest):
    try:
        audit_feedback = request.audit_feedback.strip()
        is_revision = bool(audit_feedback)
        logger.info(
            "%s started company=%s ticker=%s",
            "Revision" if is_revision else "Analysis",
            request.company_name,
            request.ticker,
        )
        safe_company = re.sub(
            r"[^A-Za-z0-9_-]",
            "",
            request.company_name.lower().replace(" ", "_"),
        )
        filename = f"{safe_company}_financial_analysis.md"

        if is_revision:
            analyst_request = f"""
            Revise the existing financial report.

            Company: {request.company_name}
            Ticker: {request.ticker}

            First, use your read_file tool to read:
            {filename}

            ORIGINAL RESEARCH:
            {request.research_findings}

            AUDITOR FEEDBACK:
            {audit_feedback}

            Correct all identified issues while preserving
            accurate information.

            Use your write_file tool to overwrite exactly:
            {filename}

            Save the complete revised Markdown report.
            """
        else:
            analyst_request = f"""
            Analyze the company using the research dossier.

            Company: {request.company_name}
            Ticker: {request.ticker}

            RESEARCH DOSSIER:
            {request.research_findings}

            Produce a comprehensive Markdown financial report
            following your system instructions.

            Save the complete report using your write_file tool.
            Use exactly this filename:
            {filename}
            """

        result = await create_analyst_agent(app.state.file_tools).ainvoke(
            {"messages": [{"role": "user", "content": analyst_request}]}
        )
        messages = result.get("messages", [])

        write_call = next(
            (
                call
                for message in messages
                if isinstance(message, AIMessage)
                for call in message.tool_calls
                if call["name"] == "write_file" or call["name"].endswith("_write_file")
            ),
            None,
        )
        if not write_call:
            raise RuntimeError("Analyst did not call MCP write_file.")

        tool_args = write_call.get("args", {})
        report_content = tool_args.get("content")
        if tool_args.get("path") != filename:
            raise ValueError("Analyst used an unexpected report filename.")
        if not isinstance(report_content, str) or not report_content.strip():
            raise ValueError("Analyst produced an empty report.")

        tool_result = next(
            (
                message
                for message in messages
                if isinstance(message, ToolMessage)
                and message.tool_call_id == write_call["id"]
            ),
            None,
        )
        if tool_result is None or getattr(tool_result, "status", None) == "error":
            raise RuntimeError("MCP failed to save the financial report.")

        logger.info(
            "Analysis completed company=%s ticker=%s report_filename=%s",
            request.company_name,
            request.ticker,
            filename,
        )
        return AnalysisResponse(final_report=report_content, report_filename=filename)

    except Exception as exc:
        logger.exception(
            "Analysis execution failed company=%s ticker=%s",
            request.company_name,
            request.ticker,
        )
        raise HTTPException(
            status_code=500,
            detail="Analysis execution failed.",
        ) from exc
