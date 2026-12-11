"use client";

import { useRef, useState } from "react";
import {
  AlertTriangle,
  FileUp,
  Loader2,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";

import { GitHubIcon } from "@/components/BrandIcons";

import type { DocumentResponse, GitHubRepoItem } from "@/lib/types";

interface SourcesManagerTabProps {
  documents: DocumentResponse[];
  projectNames: string[];
  onRefresh: () => Promise<void>;
}

const STATUS_BADGE: Record<string, string> = {
  queued: "border border-ledger-ink/12 bg-ledger-mid text-ledger-muted",
  parsing: "border border-ledger-warn/30 bg-ledger-warn/10 text-ledger-warn",
  indexed: "border border-ledger-ink/15 bg-ledger-verified text-ledger-verified-ink",
  failed: "border border-ledger-error/25 bg-ledger-error-bg text-ledger-error-ink",
};

export function SourcesManagerTab({
  documents,
  projectNames,
  onRefresh,
}: SourcesManagerTabProps) {
  const [uploadingResume, setUploadingResume] = useState(false);
  const [uploadingPdf, setUploadingPdf] = useState(false);
  const [pdfType, setPdfType] = useState<"research_paper" | "project_report" | "architecture_doc">(
    "research_paper",
  );
  const [pdfTitle, setPdfTitle] = useState("");
  const [linkedProject, setLinkedProject] = useState("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const pdfInputRef = useRef<HTMLInputElement | null>(null);

  const [repoModalOpen, setRepoModalOpen] = useState(false);
  const [repos, setRepos] = useState<GitHubRepoItem[]>([]);
  const [loadingRepos, setLoadingRepos] = useState(false);
  const [selectedRepos, setSelectedRepos] = useState<Set<string>>(new Set());
  const [syncingRepos, setSyncingRepos] = useState(false);

  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  const existingResume =
    documents.find((d) => d.source_type === "resume" && d.status === "indexed") ?? null;
  const resumeInFlight = documents.some(
    (d) => d.source_type === "resume" && (d.status === "queued" || d.status === "parsing"),
  );
  const resumeBusy = uploadingResume || resumeInFlight;

  const handleResumeUpload = async (file: File | null) => {
    if (!file) return;
    setUploadingResume(true);
    setErrorMsg(null);
    setInfoMsg(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const resp = await fetch("/api/backend/candidate/documents/resume", {
        method: "POST",
        body: form,
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => null);
        throw new Error(body?.detail || "Resume upload failed.");
      }
      setInfoMsg("Resume queued for structured extraction and indexing.");
      await onRefresh();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Resume upload failed.");
    } finally {
      setUploadingResume(false);
    }
  };

  const handleSupportingPdfUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setInfoMsg(null);

    if (!pdfFile) {
      setErrorMsg("Please select a PDF file to upload.");
      return;
    }

    const effectiveTitle =
      pdfTitle.trim() ||
      pdfFile.name
        .replace(/\.pdf$/i, "")
        .replace(/[_-]+/g, " ")
        .trim();

    if (!effectiveTitle) {
      setErrorMsg("Please enter a document title.");
      return;
    }

    setUploadingPdf(true);
    try {
      const form = new FormData();
      form.append("source_type", pdfType);
      form.append("title", effectiveTitle);
      if (linkedProject.trim()) {
        form.append("linked_project_name", linkedProject.trim());
      }
      form.append("file", pdfFile);

      const resp = await fetch("/api/backend/candidate/documents/pdf", {
        method: "POST",
        body: form,
      });
      if (!resp.ok) {
        const body = (await resp.json().catch(() => null)) as {
          detail?: string | Array<{ msg?: string }>;
        } | null;
        const detailMsg = Array.isArray(body?.detail)
          ? body.detail.map((item) => item?.msg).filter(Boolean).join(", ")
          : body?.detail;
        throw new Error(detailMsg || `PDF upload failed (${resp.status}).`);
      }
      setPdfTitle("");
      setLinkedProject("");
      setPdfFile(null);
      if (pdfInputRef.current) {
        pdfInputRef.current.value = "";
      }
      setInfoMsg(`"${effectiveTitle}" queued for parsing and indexing.`);
      await onRefresh();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "PDF upload failed.");
    } finally {
      setUploadingPdf(false);
    }
  };

  const openGithubModal = async () => {
    setRepoModalOpen(true);
    setLoadingRepos(true);
    setErrorMsg(null);
    try {
      const resp = await fetch("/api/backend/candidate/github/repos");
      if (!resp.ok) {
        const body = await resp.json().catch(() => null);
        throw new Error(body?.detail || "Failed to fetch GitHub repositories.");
      }
      const list = (await resp.json()) as GitHubRepoItem[];
      setRepos(list);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Unable to load repositories.");
    } finally {
      setLoadingRepos(false);
    }
  };

  const handleSyncRepos = async (repoNames: string[], force: boolean) => {
    if (!repoNames.length) return;
    setSyncingRepos(true);
    setErrorMsg(null);
    setInfoMsg(null);
    try {
      const resp = await fetch("/api/backend/candidate/github/sync", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repos: repoNames, force }),
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => null);
        throw new Error(body?.detail || "GitHub sync failed.");
      }
      const resData = await resp.json();
      setInfoMsg(
        `Queued ${resData.queued_documents.length} repo(s), skipped ${resData.skipped_repos.length} unchanged.`,
      );
      setRepoModalOpen(false);
      await onRefresh();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "GitHub sync failed.");
    } finally {
      setSyncingRepos(false);
    }
  };

  const handleDeleteDoc = async (docId: string) => {
    setErrorMsg(null);
    try {
      const resp = await fetch(`/api/backend/candidate/documents/${docId}`, {
        method: "DELETE",
      });
      if (!resp.ok) {
        throw new Error("Failed to delete document.");
      }
      await onRefresh();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Delete failed.");
    }
  };

  return (
    <div className="space-y-6">
      {errorMsg && (
        <div className="rounded-lg border border-ledger-error/25 bg-ledger-error-bg px-4 py-2.5 text-xs font-medium text-ledger-error-ink">
          {errorMsg}
        </div>
      )}
      {infoMsg && (
        <div className="rounded-lg border border-ledger-ink/15 bg-ledger-verified px-4 py-2.5 text-xs font-medium text-ledger-verified-ink">
          {infoMsg}
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-3">
        {/* Resume Upload */}
        <section className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-5">
          <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
            01 • Primary Source
          </div>
          <h2 className="mt-1 text-sm font-semibold text-ledger-ink">Resume PDF</h2>
          <p className="mt-1 text-xs leading-relaxed text-ledger-muted">
            Extracts structured profile JSON and indexes entity chunks. Max 15 MB.{" "}
            {existingResume && !resumeInFlight
              ? "Uploading a new resume replaces your previous resume and parsed profile only after parsing succeeds."
              : ""}
          </p>
          <label
            className={`mt-4 flex items-center justify-center gap-2 rounded-lg border border-dashed border-ledger-outline bg-ledger-canvas px-4 py-6 text-xs font-semibold text-ledger-ink transition ${
              resumeBusy ? "cursor-not-allowed opacity-60" : "cursor-pointer hover:bg-ledger-low"
            }`}
          >
            {resumeBusy ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileUp className="h-4 w-4 text-ledger-gold-ink" />
            )}
            <span>
              {uploadingResume
                ? "Uploading..."
                : resumeInFlight
                  ? "Parsing Resume..."
                  : existingResume
                    ? "Replace Resume PDF"
                    : "Choose Resume PDF"}
            </span>
            <input
              type="file"
              accept="application/pdf,.pdf"
              disabled={resumeBusy}
              className="hidden"
              onChange={(e) => {
                const selectedFile = e.target.files?.[0] ?? null;
                e.currentTarget.value = "";
                void handleResumeUpload(selectedFile);
              }}
            />
          </label>
          {resumeInFlight && (
            <p className="mt-2 text-[11px] text-ledger-warn">
              One resume can be parsed at a time. Wait until indexing finishes before uploading another.
            </p>
          )}
        </section>

        {/* Supporting PDF Upload */}
        <section className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-5">
          <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
            02 • Supporting Docs
          </div>
          <h2 className="mt-1 text-sm font-semibold text-ledger-ink">Research & Project PDFs</h2>
          <form
            noValidate
            onSubmit={(e) => void handleSupportingPdfUpload(e)}
            className="mt-3 space-y-2.5"
          >
            <select
              value={pdfType}
              onChange={(e) =>
                setPdfType(
                  e.target.value as "research_paper" | "project_report" | "architecture_doc",
                )
              }
              className="w-full rounded-lg border border-ledger-ink/20 bg-ledger-surface px-2.5 py-1.5 text-xs text-ledger-ink focus:outline-none focus:ring-2 focus:ring-ledger-gold"
            >
              <option value="research_paper">Research Paper</option>
              <option value="project_report">Project Report</option>
              <option value="architecture_doc">Architecture Doc</option>
            </select>
            <input
              type="text"
              placeholder="Document Title (auto-filled from PDF)"
              value={pdfTitle}
              onChange={(e) => setPdfTitle(e.target.value)}
              className="w-full rounded-lg border border-ledger-ink/20 bg-ledger-surface px-2.5 py-1.5 text-xs text-ledger-ink focus:outline-none focus:ring-2 focus:ring-ledger-gold"
            />
            <input
              type="text"
              list="candidate-project-names"
              placeholder="Linked Project (optional)"
              value={linkedProject}
              onChange={(e) => setLinkedProject(e.target.value)}
              className="w-full rounded-lg border border-ledger-ink/20 bg-ledger-surface px-2.5 py-1.5 text-xs text-ledger-ink focus:outline-none focus:ring-2 focus:ring-ledger-gold"
            />
            <datalist id="candidate-project-names">
              {projectNames.map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
            <label
              className={`flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-ledger-outline bg-ledger-canvas px-3 py-3 text-xs font-medium text-ledger-ink transition hover:bg-ledger-low ${
                uploadingPdf ? "cursor-not-allowed opacity-60" : ""
              }`}
            >
              <FileUp className="h-4 w-4 shrink-0 text-ledger-gold-ink" />
              <span className="truncate">
                {pdfFile
                  ? `${pdfFile.name} (${Math.max(1, Math.round(pdfFile.size / 1024))} KB)`
                  : "Choose Research / Project PDF"}
              </span>
              <input
                ref={pdfInputRef}
                type="file"
                accept="application/pdf,.pdf"
                disabled={uploadingPdf}
                onChange={(e) => {
                  const chosen = e.target.files?.[0] ?? null;
                  if (chosen && chosen.size > 15 * 1024 * 1024) {
                    setErrorMsg("PDF exceeds the maximum allowed size of 15 MB.");
                    e.currentTarget.value = "";
                    setPdfFile(null);
                    return;
                  }
                  setErrorMsg(null);
                  setPdfFile(chosen);
                  if (chosen && !pdfTitle.trim()) {
                    const inferredTitle = chosen.name
                      .replace(/\.pdf$/i, "")
                      .replace(/[_-]+/g, " ")
                      .trim();
                    if (inferredTitle) {
                      setPdfTitle(inferredTitle.slice(0, 255));
                    }
                  }
                }}
                className="hidden"
              />
            </label>
            <button
              type="submit"
              disabled={uploadingPdf}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-ledger-ink/15 bg-ledger-gold px-3 py-2 text-xs font-semibold text-ledger-ink transition hover:bg-ledger-gold-hover disabled:opacity-50"
            >
              {uploadingPdf && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              {uploadingPdf ? "Uploading PDF..." : "Upload & Index PDF"}
            </button>
          </form>
        </section>

        {/* GitHub Markdown Picker */}
        <section className="flex flex-col justify-between rounded-lg border border-ledger-ink/12 bg-ledger-surface p-5">
          <div>
            <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
              03 • Repository Docs
            </div>
            <h2 className="mt-1 text-sm font-semibold text-ledger-ink">GitHub Markdown Sync</h2>
            <p className="mt-1 text-xs leading-relaxed text-ledger-muted">
              Indexes README.md, ARCHITECTURE.md, and docs/**/*.md from your selected repositories.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void openGithubModal()}
            className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-lg border border-ledger-ink/15 bg-ledger-gold px-4 py-2.5 text-xs font-semibold text-ledger-ink transition hover:bg-ledger-gold-hover"
          >
            <GitHubIcon className="h-4 w-4" />
            Sync GitHub Repos
          </button>
        </section>
      </div>

      {/* Live Document Status Ledger Table */}
      <section className="overflow-hidden rounded-lg border border-ledger-ink/12 bg-ledger-surface">
        <div className="flex items-center justify-between border-b border-ledger-ink/10 bg-ledger-low px-5 py-3.5">
          <h2 className="font-mono text-xs font-semibold uppercase tracking-wider text-ledger-ink">
            Indexed Knowledge Sources Ledger
          </h2>
          <button
            type="button"
            onClick={() => void onRefresh()}
            className="inline-flex items-center gap-1 font-mono text-xs font-medium text-ledger-muted hover:text-ledger-ink"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {documents.length === 0 ? (
          <p className="p-8 text-center text-xs text-ledger-muted">
            No knowledge sources uploaded yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-ledger-ink/10 bg-ledger-canvas font-mono text-[11px] uppercase tracking-wider text-ledger-muted">
                  <th className="px-5 py-2.5 font-medium">Document</th>
                  <th className="px-4 py-2.5 font-medium">Source Type</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Commit / Guard</th>
                  <th className="px-5 py-2.5 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ledger-ink/8">
                {documents.map((doc) => (
                  <tr key={doc.id} className="hover:bg-ledger-canvas/60">
                    <td className="px-5 py-3.5">
                      <div className="font-semibold text-ledger-ink">{doc.title}</div>
                      {doc.error_message && (
                        <div className="mt-1 text-xs text-ledger-error">{doc.error_message}</div>
                      )}
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="rounded border border-ledger-ink/10 bg-ledger-low px-2 py-0.5 font-mono text-[11px] text-ledger-muted">
                        {doc.source_type}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-0.5 font-mono text-[11px] font-medium capitalize ${
                          STATUS_BADGE[doc.status] ?? "bg-ledger-mid text-ledger-muted"
                        }`}
                      >
                        {doc.status}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex flex-wrap items-center gap-2">
                        {doc.github_commit_sha ? (
                          <span className="rounded bg-ledger-mid px-1.5 py-0.5 font-mono text-[11px] text-ledger-ink">
                            {doc.github_commit_sha.slice(0, 8)}
                          </span>
                        ) : (
                          <span className="font-mono text-[11px] text-ledger-muted">—</span>
                        )}
                        {doc.injection_flags.length > 0 && (
                          <span
                            title={doc.injection_flags.map((f) => f.rule || f.type).join(", ")}
                            className="inline-flex items-center gap-1 rounded-full border border-ledger-error/30 bg-ledger-error-bg px-2 py-0.5 font-mono text-[11px] font-medium text-ledger-error-ink"
                          >
                            <AlertTriangle className="h-3 w-3" />
                            {doc.injection_flags.length} injection_flags stripped
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        {doc.source_type === "github_markdown" && doc.github_repo && (
                          <button
                            type="button"
                            onClick={() => void handleSyncRepos([doc.github_repo!], true)}
                            className="inline-flex items-center gap-1 rounded-md border border-ledger-ink/15 bg-ledger-surface px-2.5 py-1 text-xs font-medium text-ledger-ink hover:bg-ledger-low"
                          >
                            <RefreshCw className="h-3 w-3" />
                            Re-sync
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => void handleDeleteDoc(doc.id)}
                          className="rounded-md p-1.5 text-ledger-muted hover:bg-ledger-error-bg hover:text-ledger-error"
                          aria-label={`Delete ${doc.title}`}
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* GitHub Repo Picker Modal */}
      {repoModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ledger-ink/35 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
        >
          <div className="flex max-h-[80vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-ledger-ink/15 bg-ledger-surface shadow-[0_8px_24px_-4px_rgba(36,36,35,0.16)]">
            <div className="flex items-center justify-between border-b border-ledger-ink/10 bg-ledger-low px-5 py-3.5">
              <h3 className="text-sm font-semibold text-ledger-ink">Select GitHub Repositories</h3>
              <button
                type="button"
                onClick={() => setRepoModalOpen(false)}
                className="rounded p-1 text-ledger-muted hover:bg-ledger-mid hover:text-ledger-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 space-y-2 overflow-y-auto p-4">
              {loadingRepos ? (
                <div className="flex items-center justify-center py-8 font-mono text-xs text-ledger-muted">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Loading your GitHub repositories...
                </div>
              ) : repos.length === 0 ? (
                <p className="py-6 text-center text-xs text-ledger-muted">No repositories found.</p>
              ) : (
                repos.map((repo) => {
                  const checked = selectedRepos.has(repo.full_name);
                  return (
                    <label
                      key={repo.full_name}
                      className="flex cursor-pointer items-start gap-3 rounded-lg border border-ledger-ink/12 bg-ledger-canvas p-3 hover:bg-ledger-low"
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => {
                          const next = new Set(selectedRepos);
                          if (checked) next.delete(repo.full_name);
                          else next.add(repo.full_name);
                          setSelectedRepos(next);
                        }}
                        className="mt-0.5 h-4 w-4 rounded border-ledger-outline accent-ledger-gold"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2 font-mono text-xs font-semibold text-ledger-ink">
                          <span>{repo.full_name}</span>
                          {repo.private && (
                            <span className="rounded bg-ledger-mid px-1.5 py-0.5 text-[10px] font-medium text-ledger-muted">
                              Private
                            </span>
                          )}
                        </div>
                        {repo.description && (
                          <p className="mt-0.5 text-xs text-ledger-muted">{repo.description}</p>
                        )}
                      </div>
                    </label>
                  );
                })
              )}
            </div>
            <div className="flex items-center justify-between border-t border-ledger-ink/10 bg-ledger-low px-5 py-3">
              <span className="font-mono text-xs text-ledger-muted">{selectedRepos.size} selected</span>
              <button
                type="button"
                disabled={syncingRepos || selectedRepos.size === 0}
                onClick={() => void handleSyncRepos(Array.from(selectedRepos), false)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-ledger-ink/15 bg-ledger-gold px-4 py-2 text-xs font-semibold text-ledger-ink hover:bg-ledger-gold-hover disabled:opacity-50"
              >
                {syncingRepos && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Sync Markdown Docs
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
