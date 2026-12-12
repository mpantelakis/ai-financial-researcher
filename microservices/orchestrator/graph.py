import logging

from langgraph.graph import END, START, StateGraph

from microservices.orchestrator.nodes import (
    MAX_REVISIONS,
    analyst_node,
    auditor_node,
    researcher_node,
)
from microservices.orchestrator.state import FinancialResearchState

logger = logging.getLogger(__name__)


def route_after_audit(state: FinancialResearchState) -> str:
    """Decide whether to finish or request another revision."""

    context = (
        f"request_id={state['request_id']} "
        f"company={state['company_name']} "
        f"ticker={state['ticker']}"
    )

    if state["audit_passed"]:
        logger.info("Audit passed; workflow completed (%s)", context)
        return "end"

    if state["revision_count"] < MAX_REVISIONS:
        logger.info("Audit failed; returning report to Analyst (%s)", context)
        return "revise"

    logger.info(
        "Maximum revisions reached; workflow completed (%s) revision_count=%s",
        context,
        state["revision_count"],
    )
    return "end"


def build_workflow():
    workflow = StateGraph(FinancialResearchState)

    workflow.add_node("researcher", researcher_node)
    workflow.add_node("analyst", analyst_node)
    workflow.add_node("auditor", auditor_node)

    workflow.add_edge(START, "researcher")
    workflow.add_edge("researcher", "analyst")
    workflow.add_edge("analyst", "auditor")

    workflow.add_conditional_edges(
        "auditor",
        route_after_audit,
        {
            "end": END,
            "revise": "analyst",
        },
    )

    return workflow.compile()
