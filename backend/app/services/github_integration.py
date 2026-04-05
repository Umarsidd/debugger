from __future__ import annotations

from statistics import mean

import requests

from backend.app.config import Settings
from backend.app.models import GitHubPRReviewRequest, GitHubPRReviewResult, ReviewRequest
from backend.app.services.reviewer import ReviewService


class GitHubAutomationService:
    def __init__(self, settings: Settings, review_service: ReviewService) -> None:
        self._settings = settings
        self._review_service = review_service

    async def review_pull_request(self, request: GitHubPRReviewRequest) -> GitHubPRReviewResult:
        files = self._fetch_pull_request_files(request)
        file_reviews = {}
        comments: list[str] = []

        for file_item in files:
            patch = file_item.get("patch")
            if not patch:
                continue

            filename = file_item["filename"]
            review = await self._review_service.review(
                ReviewRequest(
                    code=patch,
                    filename=filename,
                    provider=request.provider,
                )
            )
            file_reviews[filename] = review
            comments.append(f"{filename}: score {review.score}/100. {review.summary}")

        overall_score = int(mean([review.score for review in file_reviews.values()])) if file_reviews else 0
        summary = (
            f"Reviewed {len(file_reviews)} changed files in PR #{request.pr_number}. "
            f"Average score: {overall_score}/100."
        )

        review_posted = False
        if request.post_review_comment and comments:
            review_posted = self._post_review_comment(request, summary, comments)

        return GitHubPRReviewResult(
            owner=request.owner,
            repo=request.repo,
            pr_number=request.pr_number,
            overall_score=overall_score,
            summary=summary,
            comments=comments,
            file_reviews=file_reviews,
            review_posted=review_posted,
        )

    def _fetch_pull_request_files(self, request: GitHubPRReviewRequest) -> list[dict]:
        response = requests.get(
            f"{self._settings.github_api_url}/repos/{request.owner}/{request.repo}/pulls/{request.pr_number}/files",
            headers=self._headers(request.github_token),
            timeout=self._settings.request_timeout_seconds,
        )
        response.raise_for_status()
        return response.json()

    def _post_review_comment(
        self,
        request: GitHubPRReviewRequest,
        summary: str,
        comments: list[str],
    ) -> bool:
        body = summary + "\n\n" + "\n".join(f"- {comment}" for comment in comments)
        response = requests.post(
            f"{self._settings.github_api_url}/repos/{request.owner}/{request.repo}/issues/{request.pr_number}/comments",
            headers=self._headers(request.github_token),
            json={"body": body},
            timeout=self._settings.request_timeout_seconds,
        )
        response.raise_for_status()
        return True

    def _headers(self, token: str) -> dict[str, str]:
        return {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }
