from typing import TypedDict


class FinancialResearchState(TypedDict):
    # User input
    company_name: str
    ticker: str
    research_period: str
    request_id: str

    # Researcher output
    research_findings: str

    # Analyst output
    report_filename: str

    # Auditor output
    audit_passed: bool
    audit_feedback: str

    # Workflow control
    revision_count: int
