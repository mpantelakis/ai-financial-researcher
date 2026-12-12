import json
import logging
import re

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import BaseTool

from app.agents.analyst import create_analyst_agent
from app.agents.auditor import create_auditor_agent
from app.agents.researcher import create_researcher_agent
from app.config import REPORTS_DIR
from app.tools.search_tool import MAX_SEARCHES
from app.workflow.state import FinancialResearchState

logger = logging.getLogger(__name__)


def _run_context(state: FinancialResearchState) -> str:
    return (
        f"request_id={state.get('request_id', '-')} "
        f"company={state.get('company_name')} "
        f"ticker={state.get('ticker')}"
    )


def get_final_agent_response(result: dict) -> str:
    messages = result.get("messages", [])

    for message in reversed(messages):
        if isinstance(message, AIMessage) and not message.tool_calls:
            content = message.content
            if isinstance(content, str):
                return content
            return json.dumps(content, indent=2, ensure_ascii=False)

    raise ValueError("No final AI response was returned.")


async def researcher_node(state: FinancialResearchState):
    company_name = state["company_name"]
    ticker = state["ticker"]
    research_period = state["research_period"]

    research_request = f"""
    Research this publicly traded company:

    Company: {company_name}
    Ticker: {ticker}
    Research period: {research_period}

    Investigate its business model, financial statements,
    historical performance, financial ratios, revenue
    segments, competitors, recent developments, risks,
    and growth opportunities.

    Use your web search tool actively.
    Prioritize official company reports and regulatory
    filings. Include reporting periods, currencies, and
    source URLs.

    Return a comprehensive Markdown research dossier.
    """

    logger.info("Research started (%s)", _run_context(state))

    agent, search_counter = create_researcher_agent()
    result = await agent.ainvoke(
        {"messages": [{"role": "user", "content": research_request}]}
    )

    logger.info(
        "Research completed (%s) searches=%s/%s",
        _run_context(state),
        search_counter["count"],
        MAX_SEARCHES,
    )
    return {"research_findings": get_final_agent_response(result)}


async def analyst_node(
    state: FinancialResearchState,
    file_tools: list[BaseTool],
):
    company_name = state["company_name"]
    ticker = state["ticker"]
    research_findings = state.get("research_findings")

    if not research_findings:
        raise ValueError("Researcher did not provide research findings.")

    audit_feedback = state.get("audit_feedback")
    is_revision = bool(audit_feedback)

    if is_revision:
        filename = state.get("report_filename")
        if not filename:
            raise ValueError("Report filename is missing.")
        analyst_request = f"""
        Revise the existing financial report.

        Company: {company_name}
        Ticker: {ticker}

        First, use your read_file tool to read:
        {filename}

        ORIGINAL RESEARCH:
        {research_findings}

        AUDITOR FEEDBACK:
        {audit_feedback}

        Correct all identified issues while preserving
        accurate information.

        Use your write_file tool to overwrite exactly:
        {filename}

        Save the complete revised Markdown report.
        """
        logger.info("Report revision started (%s)", _run_context(state))
    else:
        safe_company = re.sub(
            r"[^A-Za-z0-9_-]",
            "",
            company_name.lower().replace(" ", "_"),
        )
        filename = f"{safe_company}_financial_analysis.md"
        analyst_request = f"""
        Analyze the company using the research dossier.

        Company: {company_name}
        Ticker: {ticker}

        RESEARCH DOSSIER:
        {research_findings}

        Produce a comprehensive Markdown financial report
        following your system instructions.

        Save the complete report using your write_file tool.
        Use exactly this filename:
        {filename}
        """
        logger.info("Analysis started (%s)", _run_context(state))

    result = await create_analyst_agent(file_tools).ainvoke(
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

    report_location = str(REPORTS_DIR / filename)
    revision_count = state.get("revision_count", 0)
    if is_revision:
        revision_count += 1

    status = (
        f"Report {'revised' if is_revision else 'created'} successfully: "
        f"{report_location}"
    )
    logger.info(
        "%s (%s) revision_count=%s",
        status,
        _run_context(state),
        revision_count,
    )

    return {
        "final_report": report_content,
        "report_filename": filename,
        "report_file_location": report_location,
        "file_saved": True,
        "analyst_status": status,
        "revision_count": revision_count,
        "audit_feedback": "",
    }


async def auditor_node(
    state: FinancialResearchState,
    file_tools: list[BaseTool],
):
    if not state.get("file_saved"):
        raise ValueError(
            "Cannot audit: the Analyst did not successfully save the report."
        )

    research_findings = state.get("research_findings")
    if not research_findings:
        raise ValueError("Research findings are missing.")
    filename = state.get("report_filename")
    if not filename:
        raise ValueError("Report filename is missing.")

    audit_request = f"""
    Audit the financial report saved in the filesystem.

    COMPANY:
    {state["company_name"]}

    TICKER:
    {state["ticker"]}

    REPORT FILENAME:
    {filename}

    ORIGINAL RESEARCH DOSSIER:
    {research_findings}

    IMPORTANT INSTRUCTIONS:
    1. Use your MCP read_file tool to read the exact report:
       {filename}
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

    logger.info("Audit started (%s) report=%s", _run_context(state), filename)
    result = await create_auditor_agent(file_tools).ainvoke(
        {"messages": [{"role": "user", "content": audit_request}]}
    )
    messages = result.get("messages", [])

    read_call = next(
        (
            call
            for message in messages
            if isinstance(message, AIMessage)
            for call in message.tool_calls
            if call["name"] == "read_file" or call["name"].endswith("_read_file")
        ),
        None,
    )
    if not read_call:
        raise RuntimeError("Auditor did not call MCP read_file.")

    tool_args = read_call.get("args", {})
    if tool_args.get("path") != filename:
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

    audit_feedback = get_final_agent_response(result)

    match = re.search(
        r"OVERALL_RESULT\s*:\s*(PASS|FAIL)\b",
        audit_feedback,
        re.IGNORECASE,
    )
    if not match:
        raise ValueError("Auditor did not return a valid OVERALL_RESULT.")

    audit_passed = match.group(1).upper() == "PASS"
    logger.info(
        "Audit completed (%s) audit_passed=%s",
        _run_context(state),
        audit_passed,
    )

    return {
        "audit_feedback": audit_feedback,
        "audit_passed": audit_passed,
    }
