"use client";

import dynamic from "next/dynamic";
import { useRef, useState } from "react";
import {
  AlertTriangle,
  FileUp,
  Loader2,
  RefreshCw,
  Trash2,
} from "lucide-react";

import { GitHubIcon } from "@/components/BrandIcons";
import { apiRequest, fetchJson, getErrorMessage } from "@/lib/api-error";
import type { DocumentResponse, GitHubRepoItem } from "@/lib/types";

const GitHubRepoPickerModal = dynamic(
  () =>
    import("@/components/dashboard/GitHubRepoPickerModal").then(
      (m) => m.GitHubRepoPickerModal,
    ),
  { ssr: false },
);

interface SourcesManagerTabProps {
  documents: DocumentResponse[];
  projectNames: string[];
  onRefresh: () => Promise<void>;
}

const STATUS_BADGE: Record<string, string> = {
  queued: "border border-[var(--rule)] bg-[var(--surface-mid)] text-[var(--soft)]",
  parsing:
    "border border-[color-mix(in_srgb,var(--warn-ink)_30%,transparent)] bg-[color-mix(in_srgb,var(--warn-ink)_10%,transparent)] text-[var(--warn-ink)]",
  indexed:
    "border border-[color-mix(in_srgb,var(--verified-ink)_24%,transparent)] bg-[var(--verified-bg)] text-[var(--verified-ink)]",
  failed:
    "border border-[color-mix(in_srgb,var(--error-ink)_25%,transparent)] bg-[var(--error-bg)] text-[var(--error-ink)]",
};

const FIELD_CLASS =
  "w-full rounded-xl border border-[var(--rule)] bg-[var(--paper)] px-3 py-2 text-xs text-[var(--ink)] placeholder:text-[var(--soft)]/65 transition-colors focus:border-[var(--ink)] focus:outline-none";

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

  const [deletingDocId, setDeletingDocId] = useState<string | null>(null);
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
    if (file.size > 15 * 1024 * 1024) {
      setErrorMsg("Resume PDF exceeds the maximum allowed size of 15 MB.");
      return;
    }
    setUploadingResume(true);
    setErrorMsg(null);
    setInfoMsg(null);
    try {
      const form = new FormData();
      form.append("file", file);
      await apiRequest("/api/backend/candidate/documents/resume", {
        method: "POST",
        body: form,
        fallbackError: "Resume upload failed.",
      });
      setInfoMsg("Resume queued for structured extraction and indexing.");
      await onRefresh();
    } catch (err) {
      setErrorMsg(getErrorMessage(err, "Resume upload failed."));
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

      await apiRequest("/api/backend/candidate/documents/pdf", {
        method: "POST",
        body: form,
        fallbackError: "PDF upload failed.",
      });
      setPdfTitle("");
      setLinkedProject("");
      setPdfFile(null);
      if (pdfInputRef.current) {
        pdfInputRef.current.value = "";
      }
      setInfoMsg(`"${effectiveTitle}" queued for parsing and indexing.`);
      await onRefresh();
    } catch (err) {
      setErrorMsg(getErrorMessage(err, "PDF upload failed."));
    } finally {
      setUploadingPdf(false);
    }
  };

  const openGithubModal = async () => {
    setRepoModalOpen(true);
    setLoadingRepos(true);
    setErrorMsg(null);
    try {
      const list = await fetchJson<GitHubRepoItem[]>("/api/backend/candidate/github/repos", {
        fallbackError: "Failed to fetch GitHub repositories.",
      });
      setRepos(list);
    } catch (err) {
      setErrorMsg(getErrorMessage(err, "Unable to load repositories."));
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
      const resData = await fetchJson<{
        queued_documents: unknown[];
        skipped_repos: string[];
      }>("/api/backend/candidate/github/sync", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repos: repoNames, force }),
        fallbackError: "GitHub sync failed.",
      });
      setInfoMsg(
        `Queued ${resData.queued_documents.length} repo(s), skipped ${resData.skipped_repos.length} unchanged.`,
      );
      setRepoModalOpen(false);
      await onRefresh();
    } catch (err) {
      setErrorMsg(getErrorMessage(err, "GitHub sync failed."));
    } finally {
      setSyncingRepos(false);
    }
  };

  const handleDeleteDoc = async (docId: string) => {
    if (deletingDocId) return;
    setDeletingDocId(docId);
    setErrorMsg(null);
    try {
      await apiRequest(`/api/backend/candidate/documents/${docId}`, {
        method: "DELETE",
        fallbackError: "Failed to delete document.",
      });
      await onRefresh();
    } catch (err) {
      setErrorMsg(getErrorMessage(err, "Delete failed."));
    } finally {
      setDeletingDocId(null);
    }
  };

  return (
    <div className="space-y-6">
      {errorMsg && (
        <div className="rounded-xl border border-[color-mix(in_srgb,var(--error-ink)_25%,transparent)] bg-[var(--error-bg)] px-4 py-2.5 text-xs font-medium text-[var(--error-ink)]">
          {errorMsg}
        </div>
      )}
      {infoMsg && (
        <div className="rounded-xl border border-[color-mix(in_srgb,var(--verified-ink)_22%,transparent)] bg-[var(--verified-bg)] px-4 py-2.5 text-xs font-medium text-[var(--verified-ink)]">
          {infoMsg}
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-3">
        {/* Resume Upload */}
        <section className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
          <div className="font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-[var(--soft)]">
            01 • Primary Source
          </div>
          <h2 className="mt-1.5 font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
            Resume PDF
          </h2>
          <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
            Extracts structured profile JSON and indexes entity chunks. Max 15 MB.{" "}
            {existingResume && !resumeInFlight
              ? "Uploading a new resume replaces your previous resume and parsed profile only after parsing succeeds."
              : ""}
          </p>
          <label
            className={`mt-5 flex items-center justify-center gap-2 rounded-xl border border-dashed border-[color-mix(in_srgb,var(--ink)_24%,transparent)] bg-[var(--paper)] px-4 py-7 text-xs font-medium text-[var(--ink)] transition-colors ${
              resumeBusy
                ? "cursor-not-allowed opacity-60"
                : "cursor-pointer hover:border-[var(--ink)] hover:bg-[var(--surface-low)]"
            }`}
          >
            {resumeBusy ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileUp className="h-4 w-4 text-[var(--accent-gold-ink)]" />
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
            <p className="mt-2.5 text-[11px] leading-relaxed text-[var(--warn-ink)]">
              One resume can be parsed at a time. Wait until indexing finishes before uploading another.
            </p>
          )}
        </section>

        {/* Supporting PDF Upload */}
        <section className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
          <div className="font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-[var(--soft)]">
            02 • Supporting Docs
          </div>
          <h2 className="mt-1.5 font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
            Research &amp; Project PDFs
          </h2>
          <form
            noValidate
            onSubmit={(e) => void handleSupportingPdfUpload(e)}
            className="mt-4 space-y-2.5"
          >
            <select
              value={pdfType}
              aria-label="Document source type"
              onChange={(e) =>
                setPdfType(
                  e.target.value as "research_paper" | "project_report" | "architecture_doc",
                )
              }
              className={FIELD_CLASS}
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
              className={FIELD_CLASS}
            />
            <input
              type="text"
              list="candidate-project-names"
              placeholder="Linked Project (optional)"
              value={linkedProject}
              onChange={(e) => setLinkedProject(e.target.value)}
              className={FIELD_CLASS}
            />
            <datalist id="candidate-project-names">
              {projectNames.map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
            <label
              className={`flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-[color-mix(in_srgb,var(--ink)_24%,transparent)] bg-[var(--paper)] px-3 py-3 text-xs font-medium text-[var(--ink)] transition-colors hover:border-[var(--ink)] hover:bg-[var(--surface-low)] ${
                uploadingPdf ? "cursor-not-allowed opacity-60" : ""
              }`}
            >
              <FileUp className="h-4 w-4 shrink-0 text-[var(--accent-gold-ink)]" />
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
              className="btn-pill-gold w-full px-4 py-2.5 text-xs disabled:cursor-not-allowed disabled:opacity-50"
            >
              {uploadingPdf && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              {uploadingPdf ? "Uploading PDF..." : "Upload & Index PDF"}
            </button>
          </form>
        </section>

        {/* GitHub Markdown Picker */}
        <section className="flex flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
          <div>
            <div className="font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-[var(--soft)]">
              03 • Repository Docs
            </div>
            <h2 className="mt-1.5 font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
              GitHub Markdown Sync
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
              Indexes README.md, ARCHITECTURE.md, and docs/**/*.md from your selected repositories.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void openGithubModal()}
            className="btn-pill-ink mt-5 w-full px-4 py-2.5 text-xs"
          >
            <GitHubIcon className="h-4 w-4" />
            Sync GitHub Repos
          </button>
        </section>
      </div>

      {/* Live Document Status Ledger Table */}
      <section className="overflow-hidden rounded-2xl border border-[var(--rule)] bg-[var(--card)]">
        <div className="flex items-center justify-between border-b border-[var(--rule)] bg-[var(--surface-low)] px-6 py-4">
          <h2 className="font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
            Indexed Knowledge Sources Ledger
          </h2>
          <button
            type="button"
            onClick={() => void onRefresh()}
            className="btn-pill-line px-3 py-1.5 font-mono text-[11px]"
          >
            <RefreshCw className="h-3 w-3" />
            Refresh
          </button>
        </div>

        {documents.length === 0 ? (
          <p className="p-10 text-center text-xs text-[var(--soft)]">
            No knowledge sources uploaded yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--rule)] bg-[var(--paper)] font-mono text-[10px] uppercase tracking-[0.1em] text-[var(--soft)]">
                  <th className="px-6 py-3 font-medium">Document</th>
                  <th className="px-4 py-3 font-medium">Source Type</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Commit / Guard</th>
                  <th className="px-6 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--rule)]">
                {documents.map((doc) => (
                  <tr key={doc.id} className="transition-colors hover:bg-[var(--surface-low)]">
                    <td className="px-6 py-3.5">
                      <div className="font-medium text-[var(--ink)]">{doc.title}</div>
                      {doc.error_message && (
                        <div className="mt-1 text-xs text-[var(--error-ink)]">
                          {doc.error_message}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-2.5 py-0.5 font-mono text-[11px] text-[var(--soft)]">
                        {doc.source_type}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-0.5 font-mono text-[11px] font-medium capitalize ${
                          STATUS_BADGE[doc.status] ?? "bg-[var(--surface-mid)] text-[var(--soft)]"
                        }`}
                      >
                        {doc.status}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex flex-wrap items-center gap-2">
                        {doc.github_commit_sha ? (
                          <span className="rounded-md bg-[var(--surface-mid)] px-1.5 py-0.5 font-mono text-[11px] tabular-nums text-[var(--ink)]">
                            {doc.github_commit_sha.slice(0, 8)}
                          </span>
                        ) : (
                          <span className="font-mono text-[11px] text-[var(--soft)]">—</span>
                        )}
                        {doc.injection_flags.length > 0 && (
                          <span
                            title={doc.injection_flags.map((f) => f.rule || f.type).join(", ")}
                            className="inline-flex items-center gap-1 rounded-full border border-[color-mix(in_srgb,var(--error-ink)_30%,transparent)] bg-[var(--error-bg)] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[var(--error-ink)]"
                          >
                            <AlertTriangle className="h-3 w-3" />
                            {doc.injection_flags.length} injection_flags stripped
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-3.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        {doc.source_type === "github_markdown" && doc.github_repo && (
                          <button
                            type="button"
                            onClick={() => void handleSyncRepos([doc.github_repo!], true)}
                            className="btn-pill-line px-2.5 py-1 text-[11px]"
                          >
                            <RefreshCw className="h-3 w-3" />
                            Re-sync
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={deletingDocId === doc.id}
                          onClick={() => void handleDeleteDoc(doc.id)}
<<<<<<< HEAD
                          className="rounded-lg p-1.5 text-[var(--soft)] transition-colors hover:bg-[var(--error-bg)] hover:text-[var(--error-ink)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
=======
                          className="rounded-md p-1.5 text-ledger-muted hover:bg-ledger-error-bg hover:text-ledger-error disabled:opacity-50"
>>>>>>> cleaning
                          aria-label={`Delete ${doc.title}`}
                        >
                          {deletingDocId === doc.id ? (
                            <Loader2 className="h-4 w-4 animate-spin" />
                          ) : (
                            <Trash2 className="h-4 w-4" />
                          )}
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
      {repoModalOpen ? (
        <GitHubRepoPickerModal
          repos={repos}
          loadingRepos={loadingRepos}
          selectedRepos={selectedRepos}
          syncingRepos={syncingRepos}
          onToggleRepo={(fullName) => {
            const next = new Set(selectedRepos);
            if (next.has(fullName)) next.delete(fullName);
            else next.add(fullName);
            setSelectedRepos(next);
          }}
          onClose={() => setRepoModalOpen(false)}
          onSync={() => void handleSyncRepos(Array.from(selectedRepos), false)}
        />
      ) : null}
    </div>
  );
}
