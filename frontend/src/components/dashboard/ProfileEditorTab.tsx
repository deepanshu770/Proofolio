"use client";

import { useState } from "react";
import { ExternalLink, Loader2, Plus, Save, Trash2 } from "lucide-react";

import type { CandidateMeResponse, CandidatePortfolioSchema } from "@/lib/types";

interface ProfileEditorTabProps {
  me: CandidateMeResponse;
  onUpdated: (updated: CandidateMeResponse) => void;
}

function emptyPortfolio(username: string): CandidatePortfolioSchema {
  return {
    full_name: username,
    headline: "",
    summary: "",
    location: "",
    links: {},
    skill_groups: [],
    experience: [],
    projects: [],
    education: [],
    publications_or_achievements: [],
  };
}

export function ProfileEditorTab({ me, onUpdated }: ProfileEditorTabProps) {
  const initial = { ...emptyPortfolio(me.github_username), ...me.profile_json };
  const [profile, setProfile] = useState<CandidatePortfolioSchema>({
    full_name: initial.full_name || me.github_username,
    headline: initial.headline || "",
    summary: initial.summary || "",
    location: initial.location || "",
    links: initial.links ?? {},
    skill_groups: initial.skill_groups ?? [],
    experience: initial.experience ?? [],
    projects: initial.projects ?? [],
    education: initial.education ?? [],
    publications_or_achievements: initial.publications_or_achievements ?? [],
  });
  const [slug, setSlug] = useState(me.slug);
  const [isPublished, setIsPublished] = useState(me.is_published);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleSave = async () => {
    setSaving(true);
    setMessage(null);
    setErrorMsg(null);
    try {
      const resp = await fetch("/api/backend/candidate/profile", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          slug: slug.trim().toLowerCase(),
          is_published: isPublished,
          profile_json: profile,
        }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => null);
        throw new Error(err?.detail || `Failed to save profile (${resp.status})`);
      }
      const updated = (await resp.json()) as CandidateMeResponse;
      onUpdated(updated);
      setMessage("Profile saved.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Publish & URL Bar */}
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-wrap items-end gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-600">
                Public Portfolio Slug
              </label>
              <div className="mt-1 flex items-center rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm">
                <span className="text-slate-400">/u/</span>
                <input
                  type="text"
                  value={slug}
                  onChange={(e) => setSlug(e.target.value)}
                  className="ml-0.5 bg-transparent font-mono text-slate-900 focus:outline-none"
                />
              </div>
            </div>

            <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-800">
              <input
                type="checkbox"
                checked={isPublished}
                onChange={(e) => setIsPublished(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-slate-900"
              />
              Published (Publicly accessible)
            </label>
          </div>

          <div className="flex items-center gap-2.5">
            <a
              href={`/u/${me.slug}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Open /u/{me.slug}
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
            <button
              type="button"
              onClick={() => void handleSave()}
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
              Save Changes
            </button>
          </div>
        </div>

        {message && <p className="mt-3 text-xs font-medium text-emerald-700">{message}</p>}
        {errorMsg && <p className="mt-3 text-xs font-medium text-red-600">{errorMsg}</p>}
      </section>

      {/* Core Identity */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
        <h2 className="text-sm font-semibold text-slate-900">Identity & Summary</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-slate-600">Full Name</label>
            <input
              type="text"
              value={profile.full_name}
              onChange={(e) => setProfile({ ...profile, full_name: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Location</label>
            <input
              type="text"
              value={profile.location ?? ""}
              onChange={(e) => setProfile({ ...profile, location: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-600">Headline</label>
          <input
            type="text"
            value={profile.headline}
            onChange={(e) => setProfile({ ...profile, headline: e.target.value })}
            placeholder="e.g., Senior Backend & AI Systems Engineer"
            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-600">Summary</label>
          <textarea
            rows={3}
            value={profile.summary}
            onChange={(e) => setProfile({ ...profile, summary: e.target.value })}
            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-slate-600">GitHub URL</label>
            <input
              type="url"
              value={profile.links.github_url ?? ""}
              onChange={(e) =>
                setProfile({ ...profile, links: { ...profile.links, github_url: e.target.value } })
              }
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">LinkedIn URL</label>
            <input
              type="url"
              value={profile.links.linkedin_url ?? ""}
              onChange={(e) =>
                setProfile({
                  ...profile,
                  links: { ...profile.links, linkedin_url: e.target.value },
                })
              }
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Website URL</label>
            <input
              type="url"
              value={profile.links.website_url ?? ""}
              onChange={(e) =>
                setProfile({
                  ...profile,
                  links: { ...profile.links, website_url: e.target.value },
                })
              }
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Contact Email</label>
            <input
              type="email"
              value={profile.links.email ?? ""}
              onChange={(e) =>
                setProfile({ ...profile, links: { ...profile.links, email: e.target.value } })
              }
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
            />
          </div>
        </div>
      </section>

      {/* Skill Groups */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Skill Groups</h2>
          <button
            type="button"
            onClick={() =>
              setProfile({
                ...profile,
                skill_groups: [...profile.skill_groups, { domain: "", skills: [] }],
              })
            }
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Group
          </button>
        </div>

        {profile.skill_groups.map((grp, idx) => (
          <div key={idx} className="grid gap-3 rounded-lg border border-slate-200 p-3 sm:grid-cols-[200px_1fr_auto]">
            <input
              type="text"
              placeholder="Domain (e.g., Backend)"
              value={grp.domain}
              onChange={(e) => {
                const next = [...profile.skill_groups];
                next[idx] = { ...grp, domain: e.target.value };
                setProfile({ ...profile, skill_groups: next });
              }}
              className="rounded border border-slate-200 px-2.5 py-1.5 text-sm"
            />
            <input
              type="text"
              placeholder="Comma-separated skills (Python, FastAPI, pgvector)"
              value={grp.skills.join(", ")}
              onChange={(e) => {
                const next = [...profile.skill_groups];
                next[idx] = {
                  ...grp,
                  skills: e.target.value
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean),
                };
                setProfile({ ...profile, skill_groups: next });
              }}
              className="rounded border border-slate-200 px-2.5 py-1.5 text-sm"
            />
            <button
              type="button"
              onClick={() =>
                setProfile({
                  ...profile,
                  skill_groups: profile.skill_groups.filter((_, i) => i !== idx),
                })
              }
              className="p-1.5 text-slate-400 hover:text-red-600"
              aria-label="Remove skill group"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
        ))}
      </section>

      {/* Experience */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Experience</h2>
          <button
            type="button"
            onClick={() =>
              setProfile({
                ...profile,
                experience: [
                  ...profile.experience,
                  { company: "", role: "", period: "", location: "", highlights: [], technologies: [] },
                ],
              })
            }
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Experience
          </button>
        </div>

        {profile.experience.map((exp, idx) => (
          <div key={idx} className="space-y-3 rounded-lg border border-slate-200 p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="grid flex-1 gap-3 sm:grid-cols-3">
                <input
                  type="text"
                  placeholder="Company"
                  value={exp.company}
                  onChange={(e) => {
                    const next = [...profile.experience];
                    next[idx] = { ...exp, company: e.target.value };
                    setProfile({ ...profile, experience: next });
                  }}
                  className="rounded border border-slate-200 px-2.5 py-1.5 text-sm"
                />
                <input
                  type="text"
                  placeholder="Role"
                  value={exp.role}
                  onChange={(e) => {
                    const next = [...profile.experience];
                    next[idx] = { ...exp, role: e.target.value };
                    setProfile({ ...profile, experience: next });
                  }}
                  className="rounded border border-slate-200 px-2.5 py-1.5 text-sm"
                />
                <input
                  type="text"
                  placeholder="Period (e.g., 2023 – Present)"
                  value={exp.period}
                  onChange={(e) => {
                    const next = [...profile.experience];
                    next[idx] = { ...exp, period: e.target.value };
                    setProfile({ ...profile, experience: next });
                  }}
                  className="rounded border border-slate-200 px-2.5 py-1.5 text-sm"
                />
              </div>
              <button
                type="button"
                onClick={() =>
                  setProfile({
                    ...profile,
                    experience: profile.experience.filter((_, i) => i !== idx),
                  })
                }
                className="p-1.5 text-slate-400 hover:text-red-600"
                aria-label="Remove experience"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
            <textarea
              rows={3}
              placeholder="Highlights (one bullet per line)"
              value={exp.highlights.join("\n")}
              onChange={(e) => {
                const next = [...profile.experience];
                next[idx] = {
                  ...exp,
                  highlights: e.target.value
                    .split("\n")
                    .map((s) => s.trim())
                    .filter(Boolean),
                };
                setProfile({ ...profile, experience: next });
              }}
              className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-sm"
            />
            <input
              type="text"
              placeholder="Technologies (comma-separated)"
              value={exp.technologies.join(", ")}
              onChange={(e) => {
                const next = [...profile.experience];
                next[idx] = {
                  ...exp,
                  technologies: e.target.value
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean),
                };
                setProfile({ ...profile, experience: next });
              }}
              className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-sm"
            />
          </div>
        ))}
      </section>

      {/* Projects */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Projects</h2>
          <button
            type="button"
            onClick={() =>
              setProfile({
                ...profile,
                projects: [
                  ...profile.projects,
                  { name: "", tagline: "", highlights: [], technologies: [] },
                ],
              })
            }
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Project
          </button>
        </div>

        {profile.projects.map((proj, idx) => (
          <div key={idx} className="space-y-3 rounded-lg border border-slate-200 p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="grid flex-1 gap-3 sm:grid-cols-2">
                <input
                  type="text"
                  placeholder="Project Name"
                  value={proj.name}
                  onChange={(e) => {
                    const next = [...profile.projects];
                    next[idx] = { ...proj, name: e.target.value };
                    setProfile({ ...profile, projects: next });
                  }}
                  className="rounded border border-slate-200 px-2.5 py-1.5 text-sm"
                />
                <input
                  type="text"
                  placeholder="One-line Tagline"
                  value={proj.tagline}
                  onChange={(e) => {
                    const next = [...profile.projects];
                    next[idx] = { ...proj, tagline: e.target.value };
                    setProfile({ ...profile, projects: next });
                  }}
                  className="rounded border border-slate-200 px-2.5 py-1.5 text-sm"
                />
              </div>
              <button
                type="button"
                onClick={() =>
                  setProfile({
                    ...profile,
                    projects: profile.projects.filter((_, i) => i !== idx),
                  })
                }
                className="p-1.5 text-slate-400 hover:text-red-600"
                aria-label="Remove project"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <input
                type="url"
                placeholder="Repo URL"
                value={proj.repo_url ?? ""}
                onChange={(e) => {
                  const next = [...profile.projects];
                  next[idx] = { ...proj, repo_url: e.target.value };
                  setProfile({ ...profile, projects: next });
                }}
                className="rounded border border-slate-200 px-2.5 py-1.5 text-sm"
              />
              <input
                type="url"
                placeholder="Live URL"
                value={proj.live_url ?? ""}
                onChange={(e) => {
                  const next = [...profile.projects];
                  next[idx] = { ...proj, live_url: e.target.value };
                  setProfile({ ...profile, projects: next });
                }}
                className="rounded border border-slate-200 px-2.5 py-1.5 text-sm"
              />
            </div>
            <textarea
              rows={2}
              placeholder="Highlights (one per line)"
              value={proj.highlights.join("\n")}
              onChange={(e) => {
                const next = [...profile.projects];
                next[idx] = {
                  ...proj,
                  highlights: e.target.value
                    .split("\n")
                    .map((s) => s.trim())
                    .filter(Boolean),
                };
                setProfile({ ...profile, projects: next });
              }}
              className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-sm"
            />
            <input
              type="text"
              placeholder="Technologies (comma-separated)"
              value={proj.technologies.join(", ")}
              onChange={(e) => {
                const next = [...profile.projects];
                next[idx] = {
                  ...proj,
                  technologies: e.target.value
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean),
                };
                setProfile({ ...profile, projects: next });
              }}
              className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-sm"
            />
          </div>
        ))}
      </section>
    </div>
  );
}
