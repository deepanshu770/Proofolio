"use client";

import { useState } from "react";
import {
  AlertTriangle,
  FileUp,
  Github,
  Loader2,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";

import type { DocumentResponse, GitHubRepoItem } from "@/lib/types";

interface SourcesManagerTabProps {
  documents: DocumentResponse[];
  projectNames: string[];
  onRefresh: () => Promise<void>;
}

const STATUS_BADGE: Record<string, string> = {
  queued: "bg-slate-100 text-slate-700",
  parsing: "bg-blue-50 text-blue-700",
  indexed: "bg-emerald-50 text-emerald-700",
  failed: "bg-red-50 text-red-700",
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

  const [repoModalOpen, setRepoModalOpen] = useState(false);
  const [repos, setRepos] = useState<GitHubRepoItem[]>([]);
  const [loadingRepos, setLoadingRepos] = useState(false);
  const [selectedRepos, setSelectedRepos] = useState<Set<string>>(new Set());
  const [syncingRepos, setSyncingRepos] = useState(false);

  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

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
    if (!pdfFile || !pdfTitle.trim()) return;
    setUploadingPdf(true);
    setErrorMsg(null);
    setInfoMsg(null);
    try {
      const form = new FormData();
      form.append("source_type", pdfType);
      form.append("title", pdfTitle.trim());
      if (linkedProject.trim()) {
        form.append("linked_project_name", linkedProject.trim());
      }
      form.append("file", pdfFile);

      const resp = await fetch("/api/backend/candidate/documents/pdf", {
        method: "POST",
        body: form,
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => null);
        throw new Error(body?.detail || "PDF upload failed.");
      }
      setPdfTitle("");
      setLinkedProject("");
      setPdfFile(null);
      setInfoMsg("Document queued for parsing and embedding.");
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
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
          {errorMsg}
        </div>
      )}
      {infoMsg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-700">
          {infoMsg}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Resume Upload */}
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">1. Resume PDF</h2>
          <p className="mt-1 text-xs text-slate-500">
            Extracts structured profile JSON and indexes entity chunks. Max 15 MB.
          </p>
          <label className="mt-4 flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-xs font-medium text-slate-700 transition hover:bg-slate-100">
            {uploadingResume ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileUp className="h-4 w-4" />
            )}
            <span>{uploadingResume ? "Uploading..." : "Choose Resume PDF"}</span>
            <input
              type="file"
              accept="application/pdf,.pdf"
              disabled={uploadingResume}
              className="hidden"
              onChange={(e) => void handleResumeUpload(e.target.files?.[0] ?? null)}
            />
          </label>
        </section>

        {/* Supporting PDF Upload */}
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">2. Research & Project PDFs</h2>
          <form onSubmit={(e) => void handleSupportingPdfUpload(e)} className="mt-3 space-y-2.5">
            <select
              value={pdfType}
              onChange={(e) =>
                setPdfType(
                  e.target.value as "research_paper" | "project_report" | "architecture_doc",
                )
              }
              className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            >
              <option value="research_paper">Research Paper</option>
              <option value="project_report">Project Report</option>
              <option value="architecture_doc">Architecture Doc</option>
            </select>
            <input
              type="text"
              required
              placeholder="Document Title"
              value={pdfTitle}
              onChange={(e) => setPdfTitle(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            />
            <input
              type="text"
              list="candidate-project-names"
              placeholder="Linked Project (optional)"
              value={linkedProject}
              onChange={(e) => setLinkedProject(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            />
            <datalist id="candidate-project-names">
              {projectNames.map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
            <input
              type="file"
              accept="application/pdf,.pdf"
              required
              onChange={(e) => setPdfFile(e.target.files?.[0] ?? null)}
              className="block w-full text-xs text-slate-600"
            />
            <button
              type="submit"
              disabled={uploadingPdf || !pdfFile || !pdfTitle.trim()}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {uploadingPdf && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Upload & Index PDF
            </button>
          </form>
        </section>

        {/* GitHub Markdown Picker */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 flex flex-col justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">3. GitHub Markdown Sync</h2>
            <p className="mt-1 text-xs text-slate-500">
              Indexes README.md, ARCHITECTURE.md, and docs/**/*.md from your selected repositories.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void openGithubModal()}
            className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-xs font-medium text-slate-800 transition hover:bg-slate-50"
          >
            <Github className="h-4 w-4" />
            Select GitHub Repositories
          </button>
        </section>
      </div>

      {/* Live Document Status Table */}
      <section className="rounded-xl border border-slate-200 bg-white">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">Indexed Knowledge Sources</h2>
          <button
            type="button"
            onClick={() => void onRefresh()}
            className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-900"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {documents.length === 0 ? (
          <p className="p-6 text-center text-xs text-slate-500">
            No knowledge sources uploaded yet.
          </p>
        ) : (
          <div className="divide-y divide-slate-100">
            {documents.map((doc) => (
              <div key={doc.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-medium text-slate-900">{doc.title}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                      {doc.source_type}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-medium capitalize ${
                        STATUS_BADGE[doc.status] ?? "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {doc.status}
                    </span>
                    {doc.injection_flags.length > 0 && (
                      <span
                        title={doc.injection_flags.map((f) => f.rule || f.type).join(", ")}
                        className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-[11px] font-medium text-red-700 ring-1 ring-red-200"
                      >
                        <AlertTriangle className="h-3 w-3" />
                        {doc.injection_flags.length} injection flag(s) stripped
                      </span>
                    )}
                  </div>
                  {doc.github_commit_sha && (
                    <div className="mt-1 font-mono text-[11px] text-slate-500">
                      Commit SHA: {doc.github_commit_sha.slice(0, 10)}
                    </div>
                  )}
                  {doc.error_message && (
                    <div className="mt-1 text-xs text-red-600">{doc.error_message}</div>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  {doc.source_type === "github_markdown" && doc.github_repo && (
                    <button
                      type="button"
                      onClick={() => void handleSyncRepos([doc.github_repo!], true)}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <RefreshCw className="h-3 w-3" />
                      Re-sync
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => void handleDeleteDoc(doc.id)}
                    className="rounded-md p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    aria-label={`Delete ${doc.title}`}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* GitHub Repo Picker Modal */}
      {repoModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/30 p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="flex max-h-[80vh] w-full max-w-xl flex-col rounded-xl border border-slate-200 bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <h3 className="text-sm font-semibold text-slate-900">Select GitHub Repositories</h3>
              <button
                type="button"
                onClick={() => setRepoModalOpen(false)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-2">
              {loadingRepos ? (
                <div className="flex items-center justify-center py-8 text-xs text-slate-500">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Loading your GitHub repositories...
                </div>
              ) : repos.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-500">No repositories found.</p>
              ) : (
                repos.map((repo) => {
                  const checked = selectedRepos.has(repo.full_name);
                  return (
                    <label
                      key={repo.full_name}
                      className="flex cursor-pointer items-start gap-3 rounded-lg border border-slate-200 p-3 hover:bg-slate-50"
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
                        className="mt-0.5 h-4 w-4 rounded border-slate-300"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2 text-xs font-semibold text-slate-900">
                          <span>{repo.full_name}</span>
                          {repo.private && (
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                              Private
                            </span>
                          )}
                        </div>
                        {repo.description && (
                          <p className="mt-0.5 text-xs text-slate-500">{repo.description}</p>
                        )}
                      </div>
                    </label>
                  );
                })
              )}
            </div>
            <div className="flex items-center justify-between border-t border-slate-200 px-5 py-3">
              <span className="text-xs text-slate-500">{selectedRepos.size} selected</span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={syncingRepos || selectedRepos.size === 0}
                  onClick={() => void handleSyncRepos(Array.from(selectedRepos), false)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {syncingRepos && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  Sync Markdown Docs
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
