from pathlib import Path


LANGUAGE_BY_EXTENSION = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".c": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cs": "csharp",
    ".go": "go",
    ".rb": "ruby",
    ".php": "php",
    ".rs": "rust",
    ".swift": "swift",
    ".kt": "kotlin",
    ".scala": "scala",
    ".sh": "shell",
    ".sql": "sql",
    ".html": "html",
    ".css": "css",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".md": "markdown",
}


def supported_languages() -> list[str]:
    return sorted(set(LANGUAGE_BY_EXTENSION.values()) | {"plaintext"})


def detect_language(code: str, filename: str | None = None, requested_language: str | None = None) -> str:
    if requested_language:
        return requested_language.lower().strip()

    if filename:
        extension = Path(filename).suffix.lower()
        if extension in LANGUAGE_BY_EXTENSION:
            return LANGUAGE_BY_EXTENSION[extension]

    stripped = code.lstrip()
    if "import " in code and "def " in code:
        return "python"
    if "console.log" in code or "function " in code:
        return "javascript"
    if "public class " in code:
        return "java"
    if stripped.startswith("#!/bin/bash") or stripped.startswith("#!/usr/bin/env bash"):
        return "shell"
    if "SELECT " in code.upper() and " FROM " in code.upper():
        return "sql"
    return "plaintext"
