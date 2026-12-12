"""Application service for candidate documents, GitHub sync, and career insights."""

import uuid
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError
from app.core.logging import get_logger
from app.core.security import SecurityError, decrypt_token
from app.domain.ports import EmbeddingPort, GitHubProviderPort, ObjectStoragePort
from app.models.candidate import Candidate
from app.models.career_insight import CareerInsight
from app.models.document import Document
from app.repositories.candidate_repo import CandidateRepository
from app.repositories.career_insight_repo import CareerInsightRepository
from app.repositories.document_repo import DocumentRepository
from app.schemas.candidate import (
    CareerInsightCreateRequest,
    CareerInsightResponse,
    DocumentQueuedResponse,
    DocumentResponse,
    GitHubRepoItem,
    GitHubSyncReposRequest,
    GitHubSyncReposResponse,
)
from app.services.github_sync import validate_repo_full_name
from app.services.ingestion import (
    assert_no_active_resume_parse,
    delete_document_and_cascade,
    delete_s3_objects_best_effort,
    index_career_insight,
    queue_resume_document,
)
from app.services.parser import validate_pdf_bytes

logger = get_logger(__name__)


@dataclass(frozen=True)
class QueuedGitHubSyncItem:
    """Metadata needed by the controller to schedule background GitHub ingestion."""

    document_id: UUID
    repo_name: str
    encrypted_github_token: str
    response: DocumentQueuedResponse


def _decrypt_candidate_github_token(candidate: Candidate) -> str:
    """Decrypt a candidate's stored GitHub OAuth token or raise a safe domain error."""
    if not candidate.encrypted_github_token:
        raise BadRequestError("No GitHub OAuth token stored for this candidate.")
    try:
        return decrypt_token(candidate.encrypted_github_token)
    except SecurityError as exc:
        raise BadRequestError(
            "Stored GitHub OAuth token could not be decrypted. Please sign in with GitHub again.",
            internal_message=str(exc),
        ) from exc


def _to_document_response(doc: Document) -> DocumentResponse:
    """Map a `Document` ORM row into `DocumentResponse`."""
    return DocumentResponse(
        id=doc.id,
        source_type=doc.source_type,
        title=doc.title,
        s3_key=doc.s3_key,
        source_url=doc.source_url,
        linked_project_name=doc.linked_project_name,
        github_repo=doc.github_repo,
        github_commit_sha=doc.github_commit_sha,
        status=doc.status,
        injection_flags=doc.injection_flags,
        error_message=doc.error_message,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _to_insight_response(item: CareerInsight) -> CareerInsightResponse:
    """Map a `CareerInsight` ORM row into `CareerInsightResponse`."""
    return CareerInsightResponse(
        id=item.id,
        document_id=item.document_id,
        category=item.category,
        question_prompt=item.question_prompt,
        answer_text=item.answer_text,
        updated_at=item.updated_at,
    )


class DocumentService:
    """Coordinates document uploads, S3 rollback guards, GitHub sync, and career insights."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind an active database session and domain repositories."""
        self._session = session
        self._candidates = CandidateRepository(session)
        self._documents = DocumentRepository(session)
        self._insights = CareerInsightRepository(session)

    async def queue_resume_upload(
        self,
        *,
        candidate_id: UUID,
        file_bytes: bytes,
        content_type: str | None,
        filename: str | None,
        s3: ObjectStoragePort,
    ) -> tuple[DocumentQueuedResponse, str]:
        """Validate PDF, upload to S3, atomically queue DB row, and return `(response, s3_key)`."""
        validate_pdf_bytes(file_bytes, content_type=content_type, filename=filename)
        await assert_no_active_resume_parse(self._session, candidate_id)

        doc_id = uuid.uuid4()
        s3_key = f"candidates/{candidate_id}/resume/{doc_id}.pdf"
        title = (filename or "Resume.pdf")[:255]

        await s3.upload_bytes(s3_key, file_bytes, content_type="application/pdf")

        try:
            stale_failed_s3_keys = await queue_resume_document(
                session=self._session,
                candidate_id=candidate_id,
                new_doc_id=doc_id,
                new_s3_key=s3_key,
                title=title,
            )
        except Exception:
            await self._session.rollback()
            await delete_s3_objects_best_effort(s3, [s3_key])
            raise

        await delete_s3_objects_best_effort(s3, stale_failed_s3_keys, skip_key=s3_key)
        return (
            DocumentQueuedResponse(
                document_id=doc_id,
                status="queued",
                title=title,
                source_type="resume",
            ),
            s3_key,
        )

    async def queue_supporting_pdf_upload(
        self,
        *,
        candidate_id: UUID,
        source_type: str,
        title: str,
        linked_project_name: str | None,
        file_bytes: bytes,
        content_type: str | None,
        filename: str | None,
        s3: ObjectStoragePort,
    ) -> tuple[DocumentQueuedResponse, str, str]:
        """Validate PDF, upload to S3, persist queued document, and return `(resp, s3_key, title)`."""
        validate_pdf_bytes(file_bytes, content_type=content_type, filename=filename)

        clean_title = title.strip()[:255]
        if not clean_title:
            raise BadRequestError("Document title cannot be blank.")

        doc_id = uuid.uuid4()
        s3_key = f"candidates/{candidate_id}/{source_type}/{doc_id}.pdf"
        linked_project = (linked_project_name or "").strip()[:255] or None

        await s3.upload_bytes(s3_key, file_bytes, content_type="application/pdf")

        try:
            document = Document(
                id=doc_id,
                candidate_id=candidate_id,
                source_type=source_type,
                title=clean_title,
                s3_key=s3_key,
                linked_project_name=linked_project,
                status="queued",
            )
            self._session.add(document)
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            await delete_s3_objects_best_effort(s3, [s3_key])
            raise

        return (
            DocumentQueuedResponse(
                document_id=doc_id,
                status="queued",
                title=clean_title,
                source_type=source_type,
            ),
            s3_key,
            clean_title,
        )

    async def list_documents(self, candidate_id: UUID) -> list[DocumentResponse]:
        """List all documents owned by `candidate_id`."""
        docs = await self._documents.list_for_candidate(candidate_id)
        return [_to_document_response(d) for d in docs]

    async def delete_document(
        self,
        *,
        candidate_id: UUID,
        document_id: UUID,
        s3: ObjectStoragePort,
    ) -> None:
        """Delete a candidate document, its chunks, S3 object, and bump `index_version`."""
        await delete_document_and_cascade(
            session=self._session,
            candidate_id=candidate_id,
            document_id=document_id,
            s3_service=s3,
        )

    async def list_github_repos(
        self,
        *,
        candidate_id: UUID,
        github: GitHubProviderPort,
    ) -> list[GitHubRepoItem]:
        """List GitHub repositories using the candidate's encrypted OAuth token."""
        candidate = await self._candidates.get_by_id(candidate_id)
        access_token = _decrypt_candidate_github_token(candidate)
        return await github.list_repos(access_token)

    async def prepare_github_repo_sync(
        self,
        *,
        candidate_id: UUID,
        payload: GitHubSyncReposRequest,
        github: GitHubProviderPort,
    ) -> tuple[GitHubSyncReposResponse, list[QueuedGitHubSyncItem]]:
        """Queue changed GitHub repos for Markdown ingestion, returning response & job items."""
        candidate = await self._candidates.get_by_id(candidate_id)
        access_token = _decrypt_candidate_github_token(candidate)
        assert candidate.encrypted_github_token is not None

        queued_items: list[QueuedGitHubSyncItem] = []
        skipped_repos: list[str] = []

        for raw_repo in payload.repos:
            repo_name = validate_repo_full_name(raw_repo)
            _branch, html_url, latest_sha = await github.get_repo_head(access_token, repo_name)
            existing_doc = await self._documents.get_github_doc(candidate_id, repo_name)

            if (
                existing_doc is not None
                and existing_doc.status == "indexed"
                and existing_doc.github_commit_sha == latest_sha
                and not payload.force
            ):
                skipped_repos.append(repo_name)
                continue

            if existing_doc is None:
                doc = Document(
                    id=uuid.uuid4(),
                    candidate_id=candidate_id,
                    source_type="github_markdown",
                    title=repo_name,
                    github_repo=repo_name,
                    github_commit_sha=latest_sha,
                    source_url=html_url,
                    status="queued",
                )
                self._session.add(doc)
            else:
                doc = existing_doc
                doc.github_commit_sha = latest_sha
                doc.source_url = html_url
                doc.status = "queued"
                doc.error_message = None

            await self._session.commit()
            await self._session.refresh(doc)

            queued_resp = DocumentQueuedResponse(
                document_id=doc.id,
                status="queued",
                title=doc.title,
                source_type="github_markdown",
            )
            queued_items.append(
                QueuedGitHubSyncItem(
                    document_id=doc.id,
                    repo_name=repo_name,
                    encrypted_github_token=candidate.encrypted_github_token,
                    response=queued_resp,
                )
            )

        return (
            GitHubSyncReposResponse(
                queued_documents=[item.response for item in queued_items],
                skipped_repos=skipped_repos,
            ),
            queued_items,
        )

    async def list_insights(self, candidate_id: UUID) -> list[CareerInsightResponse]:
        """List all career insights authored by `candidate_id`."""
        insights = await self._insights.list_for_candidate(candidate_id)
        return [_to_insight_response(item) for item in insights]

    async def create_insight(
        self,
        *,
        candidate_id: UUID,
        payload: CareerInsightCreateRequest,
        gemini: EmbeddingPort,
    ) -> CareerInsightResponse:
        """Create a Career Insight and immediately sanitize, embed, and index it."""
        insight = CareerInsight(
            candidate_id=candidate_id,
            category=payload.category,
            question_prompt=payload.question_prompt.strip(),
            answer_text=payload.answer_text.strip(),
        )
        self._session.add(insight)
        await self._session.flush()

        indexed = await index_career_insight(
            session=self._session,
            candidate_id=candidate_id,
            insight=insight,
            gemini_service=gemini,
        )
        return _to_insight_response(indexed)

    async def delete_insight(
        self,
        *,
        candidate_id: UUID,
        insight_id: UUID,
        s3: ObjectStoragePort,
    ) -> None:
        """Delete a Career Insight and cascade removal of its indexed document and chunks."""
        insight = await self._insights.get_for_candidate(candidate_id, insight_id)
        linked_doc_id = insight.document_id
        await self._session.delete(insight)
        await self._session.commit()

        if linked_doc_id is not None:
            try:
                await delete_document_and_cascade(
                    session=self._session,
                    candidate_id=candidate_id,
                    document_id=linked_doc_id,
                    s3_service=s3,
                )
            except LookupError:
                logger.debug(
                    "insight_linked_document_already_absent",
                    insight_id=str(insight_id),
                    document_id=str(linked_doc_id),
                )
