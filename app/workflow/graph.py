import logging

from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph

from app.config import MAX_REVISIONS
from app.workflow.nodes import analyst_node, auditor_node, researcher_node
from app.workflow.state import FinancialResearchState

logger = logging.getLogger(__name__)


def route_after_audit(state: FinancialResearchState):
    request_id = state.get("request_id", "-")
    company = state.get("company_name")
    ticker = state.get("ticker")
    context = f"request_id={request_id} company={company} ticker={ticker}"

    if state.get("audit_passed"):
        logger.info("Audit passed; workflow completed (%s)", context)
        return "end"
    if state.get("revision_count", 0) >= MAX_REVISIONS:
        logger.info(
            "Maximum revisions reached; workflow completed (%s) revision_count=%s",
            context,
            state.get("revision_count", 0),
        )
        return "end"
    logger.info("Audit failed; returning report to Analyst (%s)", context)
    return "revise"


async def build_workflow(file_tools: list[BaseTool]):
    graph = StateGraph(FinancialResearchState)
    graph.add_node("researcher", researcher_node)

    async def run_analyst(state: FinancialResearchState):
        return await analyst_node(state, file_tools)

    async def run_auditor(state: FinancialResearchState):
        return await auditor_node(state, file_tools)

    graph.add_node("analyst", run_analyst)
    graph.add_node("auditor", run_auditor)

    graph.add_edge(START, "researcher")
    graph.add_edge("researcher", "analyst")
    graph.add_edge("analyst", "auditor")
    graph.add_conditional_edges(
        "auditor",
        route_after_audit,
        {"revise": "analyst", "end": END},
    )

    workflow = graph.compile()
    logger.info("Workflow compiled successfully")
    return workflow
