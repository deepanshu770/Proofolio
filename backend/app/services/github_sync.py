"""GitHub REST API v3 client for listing candidate repositories and syncing Markdown docs."""

import asyncio
import base64
import re
from dataclasses import dataclass
from typing import Any

import httpx

from app.schemas.candidate import GitHubRepoItem

_REPO_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_ROOT_DOC_NAMES = frozenset({"readme.md", "architecture.md"})
_MAX_MARKDOWN_FILES = 30
_MAX_BLOB_BYTES = 512_000


class GitHubSyncError(RuntimeError):
    """Raised when GitHub API requests fail or return invalid payloads."""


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
        raise GitHubSyncError(f"Invalid GitHub repository identifier: '{repo}'.")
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
        raw_bytes = base64.b64decode(blob_data.get("content", ""))
        return raw_bytes.decode("utf-8", errors="replace")
    return str(blob_data.get("content") or "")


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
            resp = await client.get(
                f"{self._base_url}/user/repos",
                headers=self._headers(access_token),
                params={
                    "per_page": 100,
                    "sort": "updated",
                    "affiliation": "owner,collaborator",
                },
            )
        if resp.status_code != 200:
            raise GitHubSyncError(f"GitHub API error ({resp.status_code}): {resp.text[:200]}")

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
            for item in resp.json()
        ]

    async def get_repo_head(
        self,
        access_token: str,
        repo_full_name: str,
    ) -> tuple[str, str, str]:
        """Return `(default_branch, html_url, latest_commit_sha)` for a repository."""
        repo = validate_repo_full_name(repo_full_name)
        headers = self._headers(access_token)

        async with httpx.AsyncClient(timeout=20.0) as client:
            repo_resp = await client.get(f"{self._base_url}/repos/{repo}", headers=headers)
            if repo_resp.status_code != 200:
                raise GitHubSyncError(
                    f"Failed to fetch repo '{repo}' ({repo_resp.status_code})."
                )
            repo_data = repo_resp.json()
            default_branch = repo_data.get("default_branch") or "main"
            html_url = repo_data.get("html_url") or f"https://github.com/{repo}"

            branch_resp = await client.get(
                f"{self._base_url}/repos/{repo}/branches/{default_branch}",
                headers=headers,
            )
            if branch_resp.status_code != 200:
                raise GitHubSyncError(
                    f"Failed to fetch branch '{default_branch}' for '{repo}' "
                    f"({branch_resp.status_code})."
                )
            commit_sha = branch_resp.json()["commit"]["sha"]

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
            tree_resp = await client.get(
                f"{self._base_url}/repos/{repo}/git/trees/{commit_sha}",
                headers=headers,
                params={"recursive": "1"},
            )
            if tree_resp.status_code != 200:
                raise GitHubSyncError(
                    f"Failed to fetch git tree for '{repo}' ({tree_resp.status_code})."
                )

            tree_items = tree_resp.json().get("tree", [])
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
                blob_sha = item["sha"]
                file_path = item["path"]
                async with semaphore:
                    blob_resp = await client.get(
                        f"{self._base_url}/repos/{repo}/git/blobs/{blob_sha}",
                        headers=headers,
                    )
                if blob_resp.status_code != 200:
                    return None
                return GitHubMarkdownFile(
                    path=file_path,
                    source_url=f"{html_url}/blob/{default_branch}/{file_path}",
                    content=_decode_blob_content(blob_resp.json()),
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
