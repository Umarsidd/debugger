from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from backend.app.models import Severity, StaticAnalysisFinding


SUFFIX_BY_LANGUAGE = {
    "python": ".py",
    "javascript": ".js",
    "typescript": ".ts",
    "java": ".java",
    "go": ".go",
    "ruby": ".rb",
    "php": ".php",
    "rust": ".rs",
    "shell": ".sh",
}


class StaticAnalysisRunner:
    def analyze(
        self,
        code: str,
        language: str,
        filename: str | None = None,
    ) -> tuple[list[StaticAnalysisFinding], list[str], list[str]]:
        suffix = Path(filename).suffix if filename else SUFFIX_BY_LANGUAGE.get(language, ".txt")
        findings: list[StaticAnalysisFinding] = []
        tools_run: list[str] = []
        unavailable_tools: list[str] = []
        temp_root = Path.cwd() / ".review_tmp"
        temp_root.mkdir(parents=True, exist_ok=True)
        try:
            file_descriptor, temp_name = tempfile.mkstemp(prefix="review_target_", suffix=suffix, dir=temp_root)
        except OSError:
            return findings, tools_run, unavailable_tools

        os.close(file_descriptor)
        temp_path = Path(temp_name)
        try:
            temp_path.write_text(code, encoding="utf-8")
        except OSError:
            self._safe_remove(temp_path)
            return findings, tools_run, unavailable_tools

        try:
            for tool_name, command in self._commands_for(language, temp_path):
                if not self._is_available(tool_name, command):
                    unavailable_tools.append(tool_name)
                    continue

                try:
                    result = subprocess.run(
                        command,
                        capture_output=True,
                        text=True,
                        timeout=30,
                        check=False,
                    )
                except (OSError, subprocess.SubprocessError):
                    unavailable_tools.append(tool_name)
                    continue

                parsed_findings = self._parse_output(tool_name, result.stdout, result.stderr)
                findings.extend(parsed_findings)
                tools_run.append(tool_name)
        finally:
            self._safe_remove(temp_path)

        deduped_unavailable = sorted(set(unavailable_tools) - set(tools_run))
        return findings, tools_run, deduped_unavailable

    def _commands_for(self, language: str, file_path: Path) -> list[tuple[str, list[str]]]:
        if language == "python":
            return [
                ("ruff", [sys.executable, "-m", "ruff", "check", "--output-format", "json", str(file_path)]),
                ("bandit", [sys.executable, "-m", "bandit", "-q", "-f", "json", str(file_path)]),
                ("semgrep", ["semgrep", "--quiet", "--json", "--config=auto", str(file_path)]),
            ]
        if language in {"javascript", "typescript"}:
            return [
                ("eslint", ["eslint", "-f", "json", str(file_path)]),
                ("semgrep", ["semgrep", "--quiet", "--json", "--config=auto", str(file_path)]),
            ]
        if language in {"go", "java", "php", "ruby", "rust", "shell"}:
            return [("semgrep", ["semgrep", "--quiet", "--json", "--config=auto", str(file_path)])]
        return []

    def _parse_output(self, tool_name: str, stdout: str, stderr: str) -> list[StaticAnalysisFinding]:
        payload = stdout.strip() or stderr.strip()
        if not payload:
            return []

        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            return [
                StaticAnalysisFinding(
                    tool=tool_name,
                    severity=Severity.MEDIUM,
                    message=payload.splitlines()[0][:400],
                )
            ]

        if tool_name == "ruff":
            return [
                StaticAnalysisFinding(
                    tool="ruff",
                    severity=self._severity_from_rule(item.get("code", "")),
                    message=item.get("message", "Ruff issue"),
                    line=item.get("location", {}).get("row"),
                    column=item.get("location", {}).get("column"),
                    rule_id=item.get("code"),
                )
                for item in data
            ]

        if tool_name == "bandit":
            return [
                StaticAnalysisFinding(
                    tool="bandit",
                    severity=self._severity_from_text(item.get("issue_severity", "medium")),
                    message=item.get("issue_text", "Bandit issue"),
                    line=item.get("line_number"),
                    column=None,
                    rule_id=item.get("test_id"),
                )
                for item in data.get("results", [])
            ]

        if tool_name == "eslint":
            findings: list[StaticAnalysisFinding] = []
            for file_result in data:
                for message in file_result.get("messages", []):
                    findings.append(
                        StaticAnalysisFinding(
                            tool="eslint",
                            severity=Severity.MEDIUM if message.get("severity", 1) == 1 else Severity.HIGH,
                            message=message.get("message", "ESLint issue"),
                            line=message.get("line"),
                            column=message.get("column"),
                            rule_id=message.get("ruleId"),
                        )
                    )
            return findings

        if tool_name == "semgrep":
            return [
                StaticAnalysisFinding(
                    tool="semgrep",
                    severity=self._severity_from_text(item.get("extra", {}).get("severity", "medium")),
                    message=item.get("extra", {}).get("message", "Semgrep finding"),
                    line=item.get("start", {}).get("line"),
                    column=item.get("start", {}).get("col"),
                    rule_id=item.get("check_id"),
                )
                for item in data.get("results", [])
            ]

        return []

    def _severity_from_rule(self, rule_id: str) -> Severity:
        if rule_id.startswith("F"):
            return Severity.HIGH
        if rule_id.startswith("B"):
            return Severity.MEDIUM
        return Severity.LOW

    def _severity_from_text(self, text: str) -> Severity:
        normalized = text.lower()
        if "critical" in normalized:
            return Severity.CRITICAL
        if "high" in normalized or "error" in normalized:
            return Severity.HIGH
        if "low" in normalized or "info" in normalized:
            return Severity.LOW
        return Severity.MEDIUM

    def _safe_remove(self, path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    def _is_available(self, tool_name: str, command: list[str]) -> bool:
        if command[0] == sys.executable:
            return importlib.util.find_spec(tool_name) is not None
        return shutil.which(command[0]) is not None
