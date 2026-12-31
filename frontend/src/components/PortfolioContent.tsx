import { Download, ExternalLink, FileText, Globe, Mail, MapPin } from "lucide-react";

import { GitHubIcon, LinkedInIcon } from "@/components/BrandIcons";

import { sanitizeExternalHref } from "@/lib/sse";
import type { PublicPortfolioResponse } from "@/lib/types";

interface PortfolioContentProps {
  portfolio: PublicPortfolioResponse;
}

export function PortfolioContent({ portfolio }: PortfolioContentProps) {
  const profile = portfolio.profile_json ?? {};
  const links = profile.links ?? {};

  const resumeDoc = portfolio.documents.find((d) => d.source_type === "resume" && d.download_url);
  const paperDocs = portfolio.documents.filter((d) =>
    ["research_paper", "project_report", "architecture_doc"].includes(d.source_type),
  );

  const resumeDownloadHref = sanitizeExternalHref(resumeDoc?.download_url);
  const githubHref =
    sanitizeExternalHref(links.github_url) ||
    `https://github.com/${encodeURIComponent(portfolio.github_username)}`;
  const linkedinHref = sanitizeExternalHref(links.linkedin_url);
  const websiteHref = sanitizeExternalHref(links.website_url);
  const emailHref = links.email ? sanitizeExternalHref(`mailto:${links.email}`) : null;

  return (
    <div className="space-y-6">
      {/* Candidate Identity Header */}
      <section className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-5">
          <div className="min-w-0">
            <div className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--quiet)]">
              Candidate Ledger
            </div>
            <h1 className="mt-1.5 font-serif text-3xl font-normal leading-tight tracking-[-0.02em] text-[var(--ink)] sm:text-4xl">
              {profile.full_name || portfolio.github_username}
            </h1>
            {profile.headline && (
              <p className="mt-1.5 text-base font-normal text-[var(--soft)]">{profile.headline}</p>
            )}
            <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 font-mono text-xs text-[var(--soft)]">
              {profile.location && (
                <span className="inline-flex items-center gap-1 rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-2.5 py-0.5 text-[var(--soft)]">
                  <MapPin className="h-3 w-3" aria-hidden="true" />
                  {profile.location}
                </span>
              )}
              {githubHref && (
                <a
                  href={githubHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-[var(--ink)] underline decoration-[var(--rule)] underline-offset-4 transition-colors hover:decoration-[var(--accent-ochre)]"
                >
                  <GitHubIcon className="h-3.5 w-3.5" />
                  GitHub
                </a>
              )}
              {linkedinHref && (
                <a
                  href={linkedinHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-[var(--ink)] underline decoration-[var(--rule)] underline-offset-4 transition-colors hover:decoration-[var(--accent-ochre)]"
                >
                  <LinkedInIcon className="h-3.5 w-3.5" />
                  LinkedIn
                </a>
              )}
              {websiteHref && (
                <a
                  href={websiteHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-[var(--ink)] underline decoration-[var(--rule)] underline-offset-4 transition-colors hover:decoration-[var(--accent-ochre)]"
                >
                  <Globe className="h-3.5 w-3.5" aria-hidden="true" />
                  Website
                </a>
              )}
              {emailHref && (
                <a
                  href={emailHref}
                  className="inline-flex items-center gap-1.5 text-[var(--ink)] underline decoration-[var(--rule)] underline-offset-4 transition-colors hover:decoration-[var(--accent-ochre)]"
                >
                  <Mail className="h-3.5 w-3.5" aria-hidden="true" />
                  {links.email}
                </a>
              )}
            </div>
          </div>

          {resumeDownloadHref && (
            <a
              href={resumeDownloadHref}
              target="_blank"
              rel="noopener noreferrer"
              className="btn-pill-ink px-4 py-2.5 text-xs"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Download Resume PDF
            </a>
          )}
        </div>

        {profile.summary && (
          <p className="mt-6 border-t border-[var(--rule)] pt-5 text-sm leading-relaxed text-[var(--ink)]/90 sm:text-[15px]">
            {profile.summary}
          </p>
        )}
      </section>

      {/* Skills Matrix */}
      {profile.skill_groups && profile.skill_groups.length > 0 && (
        <section className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
          <div className="flex items-baseline justify-between gap-3">
            <h2 className="font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
              Technical Skills Matrix
            </h2>
            <span className="font-mono text-[11px] uppercase tracking-[0.08em] text-[var(--quiet)]">
              {profile.skill_groups.length} domains
            </span>
          </div>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {profile.skill_groups.map((grp, idx) => (
              <div
                key={`${grp.domain}-${idx}`}
                className="rounded-xl border border-[var(--rule)] bg-[var(--surface-low)] p-4"
              >
                <div className="font-mono text-xs font-medium uppercase tracking-[0.05em] text-[var(--soft)]">
                  {grp.domain}
                </div>
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {grp.skills.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-full border border-[var(--rule)] bg-[var(--card)] px-2.5 py-0.5 text-xs text-[var(--ink)]"
                    >
                      {skill}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Experience Timeline */}
      {profile.experience && profile.experience.length > 0 && (
        <section className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
          <div className="flex items-baseline justify-between gap-3">
            <h2 className="font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
              Experience Timeline
            </h2>
            <span className="font-mono text-[11px] uppercase tracking-[0.08em] text-[var(--quiet)]">
              {profile.experience.length} {profile.experience.length === 1 ? "role" : "roles"}
            </span>
          </div>
          <div className="mt-5 space-y-7 border-l border-[var(--rule)] pl-5">
            {profile.experience.map((exp, idx) => (
              <div key={`${exp.company}-${idx}`} className="relative">
                <span
                  className="absolute -left-[25px] top-1.5 h-2.5 w-2.5 rounded-full border border-[var(--paper)] bg-[var(--accent-ochre)]"
                  aria-hidden="true"
                />
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div>
                    <h3 className="font-serif text-lg font-normal leading-snug tracking-[-0.01em] text-[var(--ink)]">
                      {exp.role}
                    </h3>
                    <div className="mt-0.5 text-xs font-medium text-[var(--soft)]">
                      {exp.company}
                      {exp.location ? ` · ${exp.location}` : ""}
                    </div>
                  </div>
                  <span className="rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-2.5 py-0.5 font-mono text-[11px] tabular-nums text-[var(--soft)]">
                    {exp.period}
                  </span>
                </div>
                {exp.highlights.length > 0 && (
                  <ul className="mt-3 list-disc space-y-1.5 pl-4 text-sm leading-relaxed text-[var(--ink)]/90">
                    {exp.highlights.map((h, hIdx) => (
                      <li key={hIdx}>{h}</li>
                    ))}
                  </ul>
                )}
                {exp.technologies.length > 0 && (
                  <div className="mt-3.5 flex flex-wrap gap-1.5">
                    {exp.technologies.map((tech) => (
                      <span
                        key={tech}
                        className="rounded-full border border-[var(--rule)] bg-[var(--surface-mid)] px-2.5 py-0.5 font-mono text-[11px] text-[var(--ink)]"
                      >
                        {tech}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Selected Projects */}
      {profile.projects && profile.projects.length > 0 && (
        <section className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
          <div className="flex items-baseline justify-between gap-3">
            <h2 className="font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
              Selected Projects
            </h2>
            <span className="font-mono text-[11px] uppercase tracking-[0.08em] text-[var(--quiet)]">
              {profile.projects.length} {profile.projects.length === 1 ? "project" : "projects"}
            </span>
          </div>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {profile.projects.map((proj, idx) => {
              const repoHref = sanitizeExternalHref(proj.repo_url);
              const liveHref = sanitizeExternalHref(proj.live_url);
              return (
                <div
                  key={`${proj.name}-${idx}`}
                  className="flex flex-col justify-between rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-5"
                >
                  <div>
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <h3 className="font-serif text-lg font-normal leading-snug tracking-[-0.01em] text-[var(--ink)]">
                          {proj.name}
                        </h3>
                        <p className="mt-1 text-xs leading-relaxed text-[var(--soft)]">
                          {proj.tagline}
                        </p>
                      </div>
                      <div className="flex items-center gap-1.5 font-mono text-[11px]">
                        {repoHref && (
                          <a
                            href={repoHref}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="btn-pill-line px-2.5 py-1 text-[11px]"
                          >
                            <GitHubIcon className="h-3 w-3" />
                            Code
                          </a>
                        )}
                        {liveHref && (
                          <a
                            href={liveHref}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="btn-pill-line px-2.5 py-1 text-[11px]"
                          >
                            <ExternalLink className="h-3 w-3" aria-hidden="true" />
                            Live
                          </a>
                        )}
                      </div>
                    </div>
                    {proj.highlights.length > 0 && (
                      <ul className="mt-3 list-disc space-y-1 pl-4 text-xs leading-relaxed text-[var(--ink)]/90">
                        {proj.highlights.map((h, hIdx) => (
                          <li key={hIdx}>{h}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                  {proj.technologies.length > 0 && (
                    <div className="mt-4 flex flex-wrap gap-1.5 border-t border-[var(--rule)] pt-3">
                      {proj.technologies.map((tech) => (
                        <span
                          key={tech}
                          className="rounded-full bg-[var(--surface-mid)] px-2.5 py-0.5 font-mono text-[11px] text-[var(--ink)]"
                        >
                          {tech}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Papers & Technical Documents */}
      {paperDocs.length > 0 && (
        <section className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
          <div className="flex items-baseline justify-between gap-3">
            <h2 className="font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
              Research Papers &amp; Technical PDFs
            </h2>
            <span className="font-mono text-[11px] uppercase tracking-[0.08em] text-[var(--quiet)]">
              {paperDocs.length} {paperDocs.length === 1 ? "document" : "documents"}
            </span>
          </div>
          <div className="mt-4 divide-y divide-[var(--rule)] overflow-hidden rounded-xl border border-[var(--rule)]">
            {paperDocs.map((doc) => {
              const dlHref = sanitizeExternalHref(doc.download_url);
              return (
                <div
                  key={doc.id}
                  className="flex items-center justify-between gap-3 bg-[var(--surface-low)] px-4 py-3.5"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[var(--rule)] bg-[var(--card)] text-[var(--soft)]">
                      <FileText className="h-4 w-4" aria-hidden="true" />
                    </span>
                    <div className="min-w-0">
                      <div className="truncate text-sm font-medium text-[var(--ink)]">
                        {doc.title}
                      </div>
                      <div className="mt-0.5 font-mono text-[11px] uppercase tracking-[0.06em] text-[var(--quiet)]">
                        {doc.source_type.replaceAll("_", " ")}
                        {doc.linked_project_name ? ` · ${doc.linked_project_name}` : ""}
                      </div>
                    </div>
                  </div>
                  {dlHref && (
                    <a
                      href={dlHref}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn-pill-line shrink-0 px-3 py-1.5 font-mono text-[11px]"
                    >
                      <Download className="h-3 w-3" aria-hidden="true" />
                      PDF
                    </a>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Education & Achievements */}
      {((profile.education && profile.education.length > 0) ||
        (profile.publications_or_achievements &&
          profile.publications_or_achievements.length > 0)) && (
        <section className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
          <h2 className="font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
            Education &amp; Achievements
          </h2>
          {profile.education && profile.education.length > 0 && (
            <div className="mt-4 space-y-3">
              {profile.education.map((edu, idx) => (
                <div
                  key={`${edu.institution}-${idx}`}
                  className="flex flex-wrap items-baseline justify-between gap-2"
                >
                  <div>
                    <div className="text-sm font-medium text-[var(--ink)]">{edu.degree}</div>
                    <div className="mt-0.5 text-xs text-[var(--soft)]">{edu.institution}</div>
                  </div>
                  <span className="font-mono text-xs tabular-nums text-[var(--quiet)]">
                    {edu.period}
                  </span>
                </div>
              ))}
            </div>
          )}
          {profile.publications_or_achievements &&
            profile.publications_or_achievements.length > 0 && (
              <ul className="mt-5 list-disc space-y-1.5 border-t border-[var(--rule)] pl-4 pt-4 text-sm leading-relaxed text-[var(--ink)]/90">
                {profile.publications_or_achievements.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            )}
        </section>
      )}
    </div>
  );
}
