from backend.app.models import CodeIssue, Severity, StaticAnalysisFinding


ISSUE_WEIGHTS = {
    Severity.LOW: 4,
    Severity.MEDIUM: 10,
    Severity.HIGH: 18,
    Severity.CRITICAL: 30,
}

STATIC_ANALYSIS_WEIGHTS = {
    Severity.LOW: 2,
    Severity.MEDIUM: 6,
    Severity.HIGH: 12,
    Severity.CRITICAL: 20,
}


def calculate_quality_score(
    issues: list[CodeIssue],
    static_findings: list[StaticAnalysisFinding],
    optimization_suggestions: list[str],
) -> tuple[int, list[str]]:
    score = 100
    breakdown: list[str] = ["Started from a perfect score of 100."]

    issue_penalty = sum(ISSUE_WEIGHTS[issue.severity] for issue in issues)
    if issue_penalty:
        score -= issue_penalty
        breakdown.append(f"Subtracted {issue_penalty} points for detected bugs, security, and performance issues.")

    static_penalty = sum(STATIC_ANALYSIS_WEIGHTS[finding.severity] for finding in static_findings)
    if static_penalty:
        score -= static_penalty
        breakdown.append(f"Subtracted {static_penalty} points from static analysis findings.")

    if optimization_suggestions:
        suggestion_penalty = min(10, len(optimization_suggestions) * 2)
        score -= suggestion_penalty
        breakdown.append(f"Subtracted {suggestion_penalty} points for remaining optimization opportunities.")

    final_score = max(0, min(100, score))
    if final_score >= 85:
        breakdown.append("Overall quality is strong with minor refinement opportunities.")
    elif final_score >= 65:
        breakdown.append("Overall quality is acceptable but needs attention before production use.")
    else:
        breakdown.append("Overall quality is risky and should be fixed before deployment.")

    return final_score, breakdown
