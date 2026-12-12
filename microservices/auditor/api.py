import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from langchain_core.messages import AIMessage, ToolMessage

from microservices.auditor.agent import create_auditor_agent
from microservices.shared.schemas import AuditRequest, AuditResponse
from microservices.tools.file_tools import create_mcp_client, get_file_tools

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    mcp_client = create_mcp_client()
    async with mcp_client.session("filesystem") as session:
        file_tools = await get_file_tools(session)
        app.state.file_tools = [tool for tool in file_tools if tool.name == "read_file"]
        if not app.state.file_tools:
            raise RuntimeError("No MCP read_file tool found.")
        yield


app = FastAPI(
    title="Auditor Service",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/audit", response_model=AuditResponse)
async def audit(request: AuditRequest):
    try:
        logger.info(
            "Audit started company=%s ticker=%s report=%s",
            request.company_name,
            request.ticker,
            request.report_filename,
        )
        audit_request = f"""
        Audit the financial report saved in the filesystem.

        COMPANY:
        {request.company_name}

        TICKER:
        {request.ticker}

        REPORT FILENAME:
        {request.report_filename}

        ORIGINAL RESEARCH DOSSIER:
        {request.research_findings}

        IMPORTANT INSTRUCTIONS:
        1. Use your MCP read_file tool to read the exact report:
           {request.report_filename}
        2. Compare the saved report against the original research
           dossier and all guidelines in your system instructions.
        3. Identify factual inaccuracies, unsupported figures,
           calculation errors, missing information and weaknesses.
        4. Provide specific and actionable corrections.
        5. Do not invent issues or financial figures.

        Return the complete audit using the required structure.
        Your response MUST contain exactly one machine-readable outcome:
        OVERALL_RESULT: PASS
        or
        OVERALL_RESULT: FAIL
        """

        result = await create_auditor_agent(app.state.file_tools).ainvoke(
            {"messages": [{"role": "user", "content": audit_request}]}
        )
        messages = result.get("messages", [])

        read_call = next(
            (
                call
                for message in messages
                if isinstance(message, AIMessage)
                for call in message.tool_calls
                if call["name"] == "read_file"
                or call["name"].endswith("_read_file")
            ),
            None,
        )
        if not read_call:
            raise RuntimeError("Auditor did not call MCP read_file.")

        tool_args = read_call.get("args", {})
        if tool_args.get("path") != request.report_filename:
            raise ValueError("Auditor read an unexpected report filename.")

        tool_result = next(
            (
                message
                for message in messages
                if isinstance(message, ToolMessage)
                and message.tool_call_id == read_call["id"]
            ),
            None,
        )
        if tool_result is None or getattr(tool_result, "status", None) == "error":
            raise RuntimeError("MCP failed to read the financial report.")

        audit_feedback = next(
            (
                message.content
                for message in reversed(messages)
                if isinstance(message, AIMessage)
                and not message.tool_calls
                and isinstance(message.content, str)
                and message.content.strip()
            ),
            None,
        )
        if not audit_feedback:
            raise ValueError("Auditor returned an empty response.")

        match = re.search(
            r"OVERALL_RESULT\s*:\s*(PASS|FAIL)\b",
            audit_feedback,
            re.IGNORECASE,
        )
        if not match:
            raise ValueError("Auditor did not return a valid OVERALL_RESULT.")

        audit_passed = match.group(1).upper() == "PASS"
        logger.info(
            "Audit completed company=%s ticker=%s audit_passed=%s",
            request.company_name,
            request.ticker,
            audit_passed,
        )
        return AuditResponse(
            audit_passed=audit_passed,
            audit_feedback=audit_feedback,
        )
    except Exception as exc:
        logger.exception(
            "Audit execution failed company=%s ticker=%s",
            request.company_name,
            request.ticker,
        )
        raise HTTPException(
            status_code=500,
            detail="Audit execution failed.",
        ) from exc
