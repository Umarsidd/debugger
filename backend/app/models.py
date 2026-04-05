from enum import Enum

from pydantic import BaseModel, Field


class IssueCategory(str, Enum):
    BUG = "bug"
    PERFORMANCE = "performance"
    SECURITY = "security"
    MAINTAINABILITY = "maintainability"


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CodeIssue(BaseModel):
    title: str
    category: IssueCategory
    severity: Severity
    explanation: str
    recommendation: str
    line: int | None = None


class StaticAnalysisFinding(BaseModel):
    tool: str
    severity: Severity
    message: str
    line: int | None = None
    column: int | None = None
    rule_id: str | None = None


class ReviewRequest(BaseModel):
    code: str = Field(..., min_length=1)
    filename: str | None = None
    language: str | None = None
    provider: str | None = None


class ReviewResult(BaseModel):
    language: str
    summary: str
    score: int
    score_breakdown: list[str]
    issues: list[CodeIssue]
    static_analysis_findings: list[StaticAnalysisFinding]
    optimization_suggestions: list[str]
    fixed_code: str
    tools_run: list[str]
    unavailable_tools: list[str]
    provider_used: str


class ReviewResponse(BaseModel):
    request: ReviewRequest
    result: ReviewResult


class GitHubPRReviewRequest(BaseModel):
    owner: str
    repo: str
    pr_number: int
    github_token: str
    provider: str | None = None
    post_review_comment: bool = False


class GitHubPRReviewResult(BaseModel):
    owner: str
    repo: str
    pr_number: int
    overall_score: int
    summary: str
    comments: list[str]
    file_reviews: dict[str, ReviewResult]
    review_posted: bool = False
