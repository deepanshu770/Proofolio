"""GitHub REST API v3 client for listing candidate repositories and syncing Markdown docs."""

import asyncio
import base64
import binascii
import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.exceptions import ExternalServiceError
from app.core.logging import get_logger
from app.schemas.candidate import GitHubRepoItem

logger = get_logger(__name__)

_REPO_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_ROOT_DOC_NAMES = frozenset({"readme.md", "architecture.md"})
_MAX_MARKDOWN_FILES = 30
_MAX_BLOB_BYTES = 512_000


class GitHubSyncError(ExternalServiceError, RuntimeError):
    """Raised when GitHub API requests fail or return invalid payloads."""

    default_status_code = 502
    default_error_code = "github_sync_error"


@dataclass(frozen=True)
class GitHubMarkdownFile:
    """Single Markdown file retrieved from a GitHub repository."""

    path: str
    source_url: str
    content: str


@dataclass(frozen=True)
class GitHubRepoBundle:
    """Latest commit SHA and Markdown files for a GitHub repository."""

    repo: str
    commit_sha: str
    default_branch: str
    html_url: str
    files: list[GitHubMarkdownFile]


def validate_repo_full_name(repo: str) -> str:
    """Ensure `repo` matches `owner/name` format to prevent path traversal."""
    cleaned = repo.strip()
    if not _REPO_NAME_RE.match(cleaned) or ".." in cleaned:
        raise GitHubSyncError(
            f"Invalid GitHub repository identifier: '{repo}'.",
            status_code=400,
            error_code="invalid_github_repo",
        )
    return cleaned


def is_target_markdown_path(path: str) -> bool:
    """Return True if `path` is `README.md`, `ARCHITECTURE.md`, or under `docs/**/*.md`."""
    lowered = path.strip().lower()
    if lowered in _ROOT_DOC_NAMES:
        return True
    return lowered.startswith("docs/") and lowered.endswith(".md")


def _decode_blob_content(blob_data: dict[str, Any]) -> str:
    """Decode a GitHub Git Blob payload from base64 or plain text into UTF-8."""
    if blob_data.get("encoding") == "base64":
        try:
            raw_bytes = base64.b64decode(blob_data.get("content", ""), validate=False)
        except (binascii.Error, ValueError) as exc:
            logger.warning("github_blob_base64_decode_failed", error=str(exc))
            return ""
        return raw_bytes.decode("utf-8", errors="replace")
    return str(blob_data.get("content") or "")


def _raise_for_github_status(resp: httpx.Response, *, context_label: str) -> None:
    """Translate non-200 GitHub REST responses into structured `GitHubSyncError`."""
    if resp.status_code == 200:
        return
    if resp.status_code == 401:
        raise GitHubSyncError(
            "GitHub OAuth token is invalid or expired. Please sign in with GitHub again.",
            status_code=401,
            error_code="github_unauthorized",
            internal_message=f"GitHub 401 while {context_label}",
        )
    if resp.status_code == 403 and resp.headers.get("x-ratelimit-remaining") == "0":
        raise GitHubSyncError(
            "GitHub API rate limit reached. Please retry later.",
            status_code=429,
            error_code="github_rate_limited",
            internal_message=f"GitHub rate limit hit while {context_label}",
        )
    if resp.status_code == 429:
        raise GitHubSyncError(
            "GitHub API rate limit reached. Please retry later.",
            status_code=429,
            error_code="github_rate_limited",
            internal_message=f"GitHub 429 while {context_label}",
        )
    if resp.status_code == 404:
        raise GitHubSyncError(
            f"GitHub resource not found while {context_label}.",
            status_code=404,
            error_code="github_not_found",
            internal_message=resp.text[:200],
        )
    raise GitHubSyncError(
        f"GitHub API error ({resp.status_code}) while {context_label}.",
        status_code=502,
        error_code="github_upstream_error",
        internal_message=resp.text[:200],
    )


async def _github_get_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    headers: dict[str, str],
    context_label: str,
    params: dict[str, Any] | None = None,
) -> Any:
    """Execute a GitHub GET request with timeout, network, status, and JSON error handling."""
    try:
        resp = await client.get(url, headers=headers, params=params)
    except httpx.TimeoutException as exc:
        raise GitHubSyncError(
            f"GitHub API timed out while {context_label}.",
            status_code=504,
            error_code="github_timeout",
            internal_message=str(exc),
        ) from exc
    except httpx.HTTPError as exc:
        raise GitHubSyncError(
            f"Unable to reach GitHub API while {context_label}.",
            status_code=502,
            error_code="github_network_error",
            internal_message=str(exc),
        ) from exc

    _raise_for_github_status(resp, context_label=context_label)
    try:
        return resp.json()
    except (json.JSONDecodeError, ValueError) as exc:
        raise GitHubSyncError(
            f"GitHub API returned an invalid response while {context_label}.",
            status_code=502,
            error_code="github_invalid_payload",
            internal_message=str(exc),
        ) from exc


class GitHubSyncService:
    """Async GitHub REST API v3 client for listing repos and syncing Markdown docs."""

    def __init__(self, base_url: str = "https://api.github.com") -> None:
        """Initialize the service targeting `base_url` (overridable for tests)."""
        self._base_url = base_url.rstrip("/")

    @staticmethod
    def _headers(access_token: str) -> dict[str, str]:
        """Build authenticated GitHub REST v3 request headers."""
        return {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "ProofFolio/1.0",
        }

    async def list_repos(self, access_token: str) -> list[GitHubRepoItem]:
        """List repositories accessible to the authenticated candidate."""
        async with httpx.AsyncClient(timeout=20.0) as client:
            payload = await _github_get_json(
                client,
                f"{self._base_url}/user/repos",
                headers=self._headers(access_token),
                context_label="listing repositories",
                params={
                    "per_page": 100,
                    "sort": "updated",
                    "affiliation": "owner,collaborator",
                },
            )

        if not isinstance(payload, list):
            raise GitHubSyncError(
                "GitHub API returned an unexpected repository list format.",
                internal_message=f"Expected list, got {type(payload).__name__}",
            )

        try:
            return [
                GitHubRepoItem(
                    full_name=item["full_name"],
                    name=item["name"],
                    description=item.get("description"),
                    html_url=item["html_url"],
                    default_branch=item.get("default_branch") or "main",
                    private=bool(item.get("private", False)),
                    updated_at=item.get("updated_at"),
                )
                for item in payload
            ]
        except (KeyError, TypeError) as exc:
            raise GitHubSyncError(
                "GitHub API returned malformed repository metadata.",
                internal_message=str(exc),
            ) from exc

    async def get_repo_head(
        self,
        access_token: str,
        repo_full_name: str,
    ) -> tuple[str, str, str]:
        """Return `(default_branch, html_url, latest_commit_sha)` for a repository."""
        repo = validate_repo_full_name(repo_full_name)
        headers = self._headers(access_token)

        async with httpx.AsyncClient(timeout=20.0) as client:
            repo_data = await _github_get_json(
                client,
                f"{self._base_url}/repos/{repo}",
                headers=headers,
                context_label=f"fetching repo '{repo}'",
            )
            default_branch = repo_data.get("default_branch") or "main"
            html_url = repo_data.get("html_url") or f"https://github.com/{repo}"

            branch_data = await _github_get_json(
                client,
                f"{self._base_url}/repos/{repo}/branches/{default_branch}",
                headers=headers,
                context_label=f"fetching branch '{default_branch}' for '{repo}'",
            )
            try:
                commit_sha = str(branch_data["commit"]["sha"])
            except (KeyError, TypeError) as exc:
                raise GitHubSyncError(
                    f"GitHub API returned incomplete branch metadata for '{repo}'.",
                    internal_message=str(exc),
                ) from exc

        return default_branch, html_url, commit_sha

    async def fetch_repo_markdown_bundle(
        self,
        access_token: str,
        repo_full_name: str,
    ) -> GitHubRepoBundle:
        """Fetch latest commit SHA and target Markdown files via Git Trees + Blobs API."""
        repo = validate_repo_full_name(repo_full_name)
        default_branch, html_url, commit_sha = await self.get_repo_head(access_token, repo)
        headers = self._headers(access_token)

        async with httpx.AsyncClient(timeout=30.0) as client:
            tree_data = await _github_get_json(
                client,
                f"{self._base_url}/repos/{repo}/git/trees/{commit_sha}",
                headers=headers,
                context_label=f"fetching git tree for '{repo}'",
                params={"recursive": "1"},
            )

            tree_items = tree_data.get("tree", []) if isinstance(tree_data, dict) else []
            selected_items = [
                item
                for item in tree_items
                if item.get("type") == "blob"
                and is_target_markdown_path(item.get("path", ""))
                and int(item.get("size") or 0) <= _MAX_BLOB_BYTES
            ][:_MAX_MARKDOWN_FILES]

            semaphore = asyncio.Semaphore(6)

            async def _fetch_blob(item: dict[str, Any]) -> GitHubMarkdownFile | None:
                """Fetch and decode one Git blob within the concurrency semaphore."""
                blob_sha = item.get("sha")
                file_path = item.get("path")
                if not blob_sha or not file_path:
                    return None
                try:
                    async with semaphore:
                        blob_resp = await client.get(
                            f"{self._base_url}/repos/{repo}/git/blobs/{blob_sha}",
                            headers=headers,
                        )
                    if blob_resp.status_code != 200:
                        logger.warning(
                            "github_blob_fetch_skipped",
                            repo=repo,
                            path=file_path,
                            status_code=blob_resp.status_code,
                        )
                        return None
                    blob_payload = blob_resp.json()
                except (httpx.HTTPError, json.JSONDecodeError, ValueError) as exc:
                    logger.warning(
                        "github_blob_fetch_error",
                        repo=repo,
                        path=file_path,
                        error=str(exc),
                    )
                    return None

                return GitHubMarkdownFile(
                    path=file_path,
                    source_url=f"{html_url}/blob/{default_branch}/{file_path}",
                    content=_decode_blob_content(blob_payload),
                )

            fetched = await asyncio.gather(*(_fetch_blob(item) for item in selected_items))

        files = [f for f in fetched if f is not None and f.content.strip()]
        return GitHubRepoBundle(
            repo=repo,
            commit_sha=commit_sha,
            default_branch=default_branch,
            html_url=html_url,
            files=files,
        )
