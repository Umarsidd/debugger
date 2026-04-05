from __future__ import annotations

from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from backend.app.config import get_settings
from backend.app.models import GitHubPRReviewRequest, ReviewRequest, ReviewResponse
from backend.app.services.github_integration import GitHubAutomationService
from backend.app.services.language_support import supported_languages
from backend.app.services.reviewer import ReviewService

settings = get_settings()
app = FastAPI(title=settings.app_name)
review_service = ReviewService(settings)
github_service = GitHubAutomationService(settings, review_service)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name}


@app.get("/languages")
async def languages() -> dict[str, list[str]]:
    return {"languages": supported_languages()}


@app.post("/review", response_model=ReviewResponse)
async def review_code(
    code: str | None = Form(default=None),
    language: str | None = Form(default=None),
    filename: str | None = Form(default=None),
    provider: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
) -> ReviewResponse:
    if not code and not file:
        raise HTTPException(status_code=400, detail="Provide either a code snippet or a file upload.")

    uploaded_filename = filename or (file.filename if file else None)
    if file is not None:
        payload = await file.read()
        if len(payload) > settings.max_file_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds the {settings.max_file_bytes} byte limit.",
            )
        try:
            code = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="Only UTF-8 text files are supported.") from exc

    request = ReviewRequest(
        code=code or "",
        filename=uploaded_filename,
        language=language,
        provider=provider,
    )
    result = await review_service.review(request)
    return ReviewResponse(request=request, result=result)


@app.post("/github/review-pr")
async def review_pull_request(request: GitHubPRReviewRequest):
    try:
        return await github_service.review_pull_request(request)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
