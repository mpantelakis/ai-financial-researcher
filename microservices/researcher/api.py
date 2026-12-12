import logging

from fastapi import FastAPI, HTTPException

from microservices.researcher.agent import create_researcher_agent
from microservices.shared.schemas import ResearchRequest, ResearchResponse

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Researcher Service",
    version="1.0.0",
)


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/research", response_model=ResearchResponse)
async def research(request: ResearchRequest):
    logger.info(
        "Research started company=%s ticker=%s",
        request.company_name,
        request.ticker,
    )
    try:
        research_request = f"""
        Research this publicly traded company:

        Company: {request.company_name}
        Ticker: {request.ticker}
        Research period: {request.research_period}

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

        agent, search_counter = create_researcher_agent()

        result = await agent.ainvoke(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": research_request,
                    }
                ]
            }
        )

        logger.info(
            "Research completed company=%s ticker=%s searches=%s/10",
            request.company_name,
            request.ticker,
            search_counter["count"],
        )

        # Extract the final assistant response.
        findings = next(
            (
                message.content
                for message in reversed(result["messages"])
                if getattr(message, "type", None) == "ai"
                and not getattr(message, "tool_calls", None)
            ),
            None,
        )

        if not isinstance(findings, str) or not findings.strip():
            raise ValueError("Researcher returned an empty response.")

        return ResearchResponse(research_findings=findings)

    except Exception as exc:
        logger.exception(
            "Research execution failed company=%s ticker=%s",
            request.company_name,
            request.ticker,
        )
        raise HTTPException(
            status_code=500,
            detail="Research execution failed.",
        ) from exc
