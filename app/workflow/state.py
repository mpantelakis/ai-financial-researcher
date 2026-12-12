from typing import Required, TypedDict


class FinancialResearchState(TypedDict, total=False):
    company_name: Required[str]
    ticker: Required[str]
    research_period: Required[str]
    request_id: str

    research_findings: str

    final_report: str
    report_filename: str
    report_file_location: str

    file_saved: bool
    analyst_status: str

    audit_feedback: str
    audit_passed: bool
    revision_count: int
