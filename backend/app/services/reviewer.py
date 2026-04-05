from __future__ import annotations

import json
import re

from backend.app.config import Settings
from backend.app.models import (
    CodeIssue,
    IssueCategory,
    ReviewRequest,
    ReviewResult,
    Severity,
    StaticAnalysisFinding,
)
from backend.app.services.language_support import detect_language
from backend.app.services.providers import build_provider
from backend.app.services.scoring import calculate_quality_score
from backend.app.services.static_analysis import StaticAnalysisRunner


class ReviewService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._static_runner = StaticAnalysisRunner()

    async def review(self, request: ReviewRequest) -> ReviewResult:
        language = detect_language(request.code, request.filename, request.language)
        heuristic_issues, heuristic_suggestions = self._heuristic_analysis(request.code, language)
        static_findings, tools_run, unavailable_tools = self._static_runner.analyze(
            request.code,
            language,
            request.filename,
        )

        llm_payload, provider_used = await self._llm_review(
            request=request,
            language=language,
            heuristic_issues=heuristic_issues,
            static_findings=static_findings,
        )

        llm_issues = self._parse_llm_issues(llm_payload.get("issues", []))
        issues = heuristic_issues + llm_issues
        optimization_suggestions = self._merge_suggestions(
            heuristic_suggestions,
            llm_payload.get("optimization_suggestions", []),
        )
        score, score_breakdown = calculate_quality_score(issues, static_findings, optimization_suggestions)

        fixed_code = llm_payload.get("fixed_code") or request.code
        summary = llm_payload.get("summary") or self._default_summary(issues, static_findings, provider_used)

        return ReviewResult(
            language=language,
            summary=summary,
            score=score,
            score_breakdown=score_breakdown,
            issues=issues,
            static_analysis_findings=static_findings,
            optimization_suggestions=optimization_suggestions,
            fixed_code=fixed_code,
            tools_run=tools_run,
            unavailable_tools=unavailable_tools,
            provider_used=provider_used,
        )

    async def _llm_review(
        self,
        request: ReviewRequest,
        language: str,
        heuristic_issues: list[CodeIssue],
        static_findings: list[StaticAnalysisFinding],
    ) -> tuple[dict, str]:
        provider = build_provider(self._settings, request.provider)
        if provider.provider_name == "fallback":
            return self._extract_json(await provider.generate([])), provider.provider_name

        prompt_messages = self._build_prompt_messages(
            language=language,
            filename=request.filename or "snippet",
            heuristic_issues=heuristic_issues,
            static_findings=static_findings,
            code=request.code,
        )

        raw_response = await provider.generate(prompt_messages)
        payload = self._extract_json(raw_response)
        return payload, provider.provider_name

    def _build_prompt_messages(
        self,
        language: str,
        filename: str,
        heuristic_issues: list[CodeIssue],
        static_findings: list[StaticAnalysisFinding],
        code: str,
    ):
        from langchain_core.prompts import ChatPromptTemplate

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are an expert AI code reviewer. "
                    "Return strict JSON with keys: summary, issues, optimization_suggestions, fixed_code. "
                    "Each issue must contain title, category, severity, explanation, recommendation, and optional line. "
                    "Focus on bugs, performance, and security risks. Keep the fixed_code executable and production-minded.",
                ),
                (
                    "human",
                    "Language: {language}\n"
                    "Filename: {filename}\n"
                    "Known heuristic issues: {heuristic_issues}\n"
                    "Static analysis findings: {static_findings}\n"
                    "Review this code and provide a corrected version.\n"
                    "Code:\n```{language}\n{code}\n```",
                ),
            ]
        )
        prompt_value = prompt.invoke(
            {
                "language": language,
                "filename": filename,
                "heuristic_issues": json.dumps([issue.model_dump(mode="json") for issue in heuristic_issues]),
                "static_findings": json.dumps([finding.model_dump(mode="json") for finding in static_findings]),
                "code": code,
            }
        )
        return prompt_value.to_messages()

    def _extract_json(self, text: str) -> dict:
        if not text.strip():
            return {}

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            return {}

        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}

    def _parse_llm_issues(self, items: list[dict]) -> list[CodeIssue]:
        parsed: list[CodeIssue] = []
        for item in items:
            try:
                parsed.append(CodeIssue.model_validate(item))
            except Exception:
                continue
        return parsed

    def _merge_suggestions(self, heuristic_suggestions: list[str], llm_suggestions: list[str]) -> list[str]:
        merged: list[str] = []
        for suggestion in [*heuristic_suggestions, *llm_suggestions]:
            normalized = suggestion.strip()
            if normalized and normalized not in merged:
                merged.append(normalized)
        return merged

    def _heuristic_analysis(self, code: str, language: str) -> tuple[list[CodeIssue], list[str]]:
        issues: list[CodeIssue] = []
        suggestions: list[str] = []
        lines = code.splitlines()

        def add_issue(
            title: str,
            category: IssueCategory,
            severity: Severity,
            explanation: str,
            recommendation: str,
            line: int | None = None,
        ) -> None:
            issues.append(
                CodeIssue(
                    title=title,
                    category=category,
                    severity=severity,
                    explanation=explanation,
                    recommendation=recommendation,
                    line=line,
                )
            )

        mutable_default_match = re.search(r"def\s+\w+\([^)]*=\s*(\[\]|\{\})", code)
        if language == "python" and mutable_default_match:
            add_issue(
                title="Mutable default argument",
                category=IssueCategory.BUG,
                severity=Severity.HIGH,
                explanation="Mutable defaults are shared across function calls and can cause hidden state bugs.",
                recommendation="Use None as the default and initialize the list or dict inside the function.",
                line=self._line_for_offset(code, mutable_default_match.start()),
            )

        broad_except_match = re.search(r"except\s*:", code)
        if broad_except_match:
            add_issue(
                title="Bare exception handler",
                category=IssueCategory.BUG,
                severity=Severity.MEDIUM,
                explanation="Catching every exception can mask production failures and make debugging harder.",
                recommendation="Catch specific exception types and log or re-raise unexpected failures.",
                line=self._line_for_offset(code, broad_except_match.start()),
            )

        eval_match = re.search(r"\beval\s*\(", code)
        if eval_match:
            add_issue(
                title="Dynamic eval usage",
                category=IssueCategory.SECURITY,
                severity=Severity.CRITICAL,
                explanation="Using eval on dynamic content can lead to code execution vulnerabilities.",
                recommendation="Replace eval with a safer parser or explicit dispatch logic.",
                line=self._line_for_offset(code, eval_match.start()),
            )

        subprocess_shell_match = re.search(r"subprocess\.(run|Popen)\([^)]*shell\s*=\s*True", code)
        if subprocess_shell_match:
            add_issue(
                title="Shell execution enabled",
                category=IssueCategory.SECURITY,
                severity=Severity.HIGH,
                explanation="shell=True increases the risk of command injection when inputs are not tightly controlled.",
                recommendation="Pass command arguments as a list and keep shell=False unless absolutely required.",
                line=self._line_for_offset(code, subprocess_shell_match.start()),
            )

        hardcoded_secret_match = re.search(r"(password|secret|api_key)\s*=\s*['\"][^'\"]+['\"]", code, flags=re.IGNORECASE)
        if hardcoded_secret_match:
            add_issue(
                title="Hardcoded secret",
                category=IssueCategory.SECURITY,
                severity=Severity.HIGH,
                explanation="Embedding secrets in source code risks credential leakage through logs, commits, and builds.",
                recommendation="Load secrets from environment variables or a dedicated secrets manager.",
                line=self._line_for_offset(code, hardcoded_secret_match.start()),
            )

        sql_concat_match = re.search(r"(SELECT|INSERT|UPDATE|DELETE).*(\+|%s|f['\"])", code, flags=re.IGNORECASE | re.DOTALL)
        if sql_concat_match:
            add_issue(
                title="Potential SQL injection",
                category=IssueCategory.SECURITY,
                severity=Severity.CRITICAL,
                explanation="Building SQL with string concatenation can expose the query to injection attacks.",
                recommendation="Use parameterized queries or an ORM query builder.",
                line=self._line_for_offset(code, sql_concat_match.start()),
            )

        inner_html_match = re.search(r"\.innerHTML\s*=", code)
        if inner_html_match:
            add_issue(
                title="Unsafe DOM injection",
                category=IssueCategory.SECURITY,
                severity=Severity.HIGH,
                explanation="Assigning arbitrary content to innerHTML can introduce XSS vulnerabilities.",
                recommendation="Use textContent or sanitize the HTML before injecting it into the DOM.",
                line=self._line_for_offset(code, inner_html_match.start()),
            )

        nested_loop_count = sum(1 for line in lines if "for " in line or "while " in line)
        if nested_loop_count >= 3:
            suggestions.append("Inspect nested loops and repeated passes over data structures for optimization opportunities.")

        if len(lines) > 200:
            suggestions.append("Break long functions or files into smaller units to improve readability and testability.")

        if "print(" in code or "console.log(" in code:
            suggestions.append("Replace debug logging with structured logging and appropriate log levels for production workflows.")

        return issues, suggestions

    def _default_summary(
        self,
        issues: list[CodeIssue],
        static_findings: list[StaticAnalysisFinding],
        provider_used: str,
    ) -> str:
        return (
            f"Detected {len(issues)} review issues and {len(static_findings)} static analysis findings. "
            f"Provider used: {provider_used}."
        )

    def _line_for_offset(self, source: str, offset: int) -> int:
        return source[:offset].count("\n") + 1
