"use client";

import { Loader2, X } from "lucide-react";

import type { GitHubRepoItem } from "@/lib/types";

interface GitHubRepoPickerModalProps {
  repos: GitHubRepoItem[];
  loadingRepos: boolean;
  selectedRepos: Set<string>;
  syncingRepos: boolean;
  onToggleRepo: (fullName: string) => void;
  onClose: () => void;
  onSync: () => void;
}

export function GitHubRepoPickerModal({
  repos,
  loadingRepos,
  selectedRepos,
  syncingRepos,
  onToggleRepo,
  onClose,
  onSync,
}: GitHubRepoPickerModalProps) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="github-repo-modal-title"
    >
      <div className="flex max-h-[80vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-[var(--rule)] bg-[var(--card)] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[var(--rule)] bg-[var(--surface-low)] px-6 py-4">
          <h3
            id="github-repo-modal-title"
            className="font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]"
          >
            Select GitHub Repositories
          </h3>
          <button
            type="button"
            aria-label="Close repository selector"
            onClick={onClose}
            className="rounded-full p-1.5 text-[var(--soft)] transition-colors hover:bg-[var(--surface-mid)] hover:text-[var(--ink)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex-1 space-y-2 overflow-y-auto p-4">
          {loadingRepos ? (
            <div className="flex items-center justify-center py-8 font-mono text-xs text-[var(--soft)]">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Loading your GitHub repositories...
            </div>
          ) : repos.length === 0 ? (
            <p className="py-6 text-center text-xs text-[var(--soft)]">No repositories found.</p>
          ) : (
            repos.map((repo) => {
              const checked = selectedRepos.has(repo.full_name);
              return (
                <label
                  key={repo.full_name}
                  className="flex cursor-pointer items-start gap-3 rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-3.5 transition-colors hover:bg-[var(--surface-low)]"
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => onToggleRepo(repo.full_name)}
                    className="mt-0.5 h-4 w-4 rounded border-[var(--rule)] accent-[var(--accent-ochre)]"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 font-mono text-xs font-medium text-[var(--ink)]">
                      <span>{repo.full_name}</span>
                      {repo.private && (
                        <span className="rounded-full bg-[var(--surface-mid)] px-2 py-0.5 text-[10px] font-medium text-[var(--soft)]">
                          Private
                        </span>
                      )}
                    </div>
                    {repo.description && (
                      <p className="mt-1 text-xs leading-relaxed text-[var(--soft)]">
                        {repo.description}
                      </p>
                    )}
                  </div>
                </label>
              );
            })
          )}
        </div>
        <div className="flex items-center justify-between border-t border-[var(--rule)] bg-[var(--surface-low)] px-6 py-3.5">
          <span className="font-mono text-xs tabular-nums text-[var(--soft)]">
            {selectedRepos.size} selected
          </span>
          <button
            type="button"
            disabled={syncingRepos || selectedRepos.size === 0}
            onClick={onSync}
            className="btn-pill-gold px-4 py-2 text-xs disabled:cursor-not-allowed disabled:opacity-50"
          >
            {syncingRepos && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            Sync Markdown Docs
          </button>
        </div>
      </div>
    </div>
  );
}
