from pydantic import BaseModel, Field

# =========================
# Researcher
# =========================


class ResearchRequest(BaseModel):
    company_name: str = Field(min_length=1)
    ticker: str = "PRIVATE"
    research_period: str = "2022-2025, using the latest available annual reports"


class ResearchResponse(BaseModel):
    research_findings: str = Field(min_length=1)


# =========================
# Analyst
# =========================


class AnalysisRequest(BaseModel):
    company_name: str = Field(min_length=1)
    ticker: str
    research_findings: str = Field(min_length=1)
    audit_feedback: str = ""


class AnalysisResponse(BaseModel):
    final_report: str = Field(min_length=1)
    report_filename: str


# =========================
# Auditor
# =========================


class AuditRequest(BaseModel):
    company_name: str = Field(min_length=1)
    ticker: str
    research_findings: str = Field(min_length=1)
    report_filename: str = Field(min_length=1)


class AuditResponse(BaseModel):
    audit_passed: bool
    audit_feedback: str = Field(min_length=1)
