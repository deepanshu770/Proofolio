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

  const githubHref = sanitizeExternalHref(links.github_url) || `https://github.com/${portfolio.github_username}`;
  const linkedinHref = sanitizeExternalHref(links.linkedin_url);
  const websiteHref = sanitizeExternalHref(links.website_url);
  const emailHref = links.email ? sanitizeExternalHref(`mailto:${links.email}`) : null;

  return (
    <div className="space-y-6">
      {/* Candidate Identity Header */}
      <section className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
              Candidate Ledger
            </div>
            <h1 className="mt-1 text-2xl font-semibold tracking-[-0.015em] text-ledger-ink sm:text-3xl">
              {profile.full_name || portfolio.github_username}
            </h1>
            {profile.headline && (
              <p className="mt-1 text-base font-medium text-ledger-muted">{profile.headline}</p>
            )}
            <div className="mt-3.5 flex flex-wrap items-center gap-3 font-mono text-xs text-ledger-muted">
              {profile.location && (
                <span className="inline-flex items-center gap-1 rounded border border-ledger-ink/10 bg-ledger-low px-2 py-0.5">
                  <MapPin className="h-3 w-3" />
                  {profile.location}
                </span>
              )}
              {githubHref && (
                <a
                  href={githubHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-ledger-ink underline decoration-ledger-outline underline-offset-2 hover:text-ledger-gold-ink"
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
                  className="inline-flex items-center gap-1 text-ledger-ink underline decoration-ledger-outline underline-offset-2 hover:text-ledger-gold-ink"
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
                  className="inline-flex items-center gap-1 text-ledger-ink underline decoration-ledger-outline underline-offset-2 hover:text-ledger-gold-ink"
                >
                  <Globe className="h-3.5 w-3.5" />
                  Website
                </a>
              )}
              {emailHref && (
                <a
                  href={emailHref}
                  className="inline-flex items-center gap-1 text-ledger-ink underline decoration-ledger-outline underline-offset-2 hover:text-ledger-gold-ink"
                >
                  <Mail className="h-3.5 w-3.5" />
                  {links.email}
                </a>
              )}
            </div>
          </div>

          {resumeDoc?.download_url && (
            <a
              href={resumeDoc.download_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 rounded-lg border border-ledger-ink/15 bg-ledger-gold px-4 py-2 text-xs font-semibold text-ledger-ink transition hover:bg-ledger-gold-hover"
            >
              <Download className="h-3.5 w-3.5" />
              Download Resume PDF
            </a>
          )}
        </div>

        {profile.summary && (
          <p className="mt-5 border-t border-ledger-ink/10 pt-4 text-sm leading-relaxed text-ledger-ink/90">
            {profile.summary}
          </p>
        )}
      </section>

      {/* Skills Matrix */}
      {profile.skill_groups && profile.skill_groups.length > 0 && (
        <section className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-6">
          <h2 className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
            Technical Skills Matrix
          </h2>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {profile.skill_groups.map((grp, idx) => (
              <div
                key={`${grp.domain}-${idx}`}
                className="rounded-lg border border-ledger-ink/8 bg-ledger-low/50 p-3.5"
              >
                <div className="font-mono text-xs font-semibold text-ledger-ink">{grp.domain}</div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {grp.skills.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-md border border-ledger-ink/12 bg-ledger-surface px-2 py-0.5 text-xs text-ledger-ink"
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
        <section className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-6">
          <h2 className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
            Experience Timeline
          </h2>
          <div className="mt-5 space-y-6 border-l border-ledger-outline pl-5">
            {profile.experience.map((exp, idx) => (
              <div key={`${exp.company}-${idx}`} className="relative">
                <span className="absolute -left-[25px] top-1.5 h-2.5 w-2.5 rounded-full border border-ledger-ink/30 bg-ledger-gold" />
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold text-ledger-ink">{exp.role}</h3>
                    <div className="text-xs font-medium text-ledger-muted">
                      {exp.company}
                      {exp.location ? ` • ${exp.location}` : ""}
                    </div>
                  </div>
                  <span className="rounded border border-ledger-ink/10 bg-ledger-low px-2 py-0.5 font-mono text-xs tabular-nums text-ledger-muted">
                    {exp.period}
                  </span>
                </div>
                {exp.highlights.length > 0 && (
                  <ul className="mt-2.5 list-disc space-y-1.5 pl-4 text-sm leading-relaxed text-ledger-ink/90">
                    {exp.highlights.map((h, hIdx) => (
                      <li key={hIdx}>{h}</li>
                    ))}
                  </ul>
                )}
                {exp.technologies.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {exp.technologies.map((tech) => (
                      <span
                        key={tech}
                        className="rounded bg-ledger-mid px-2 py-0.5 font-mono text-[11px] text-ledger-ink"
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
        <section className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-6">
          <h2 className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
            Selected Projects
          </h2>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {profile.projects.map((proj, idx) => {
              const repoHref = sanitizeExternalHref(proj.repo_url);
              const liveHref = sanitizeExternalHref(proj.live_url);
              return (
                <div
                  key={`${proj.name}-${idx}`}
                  className="flex flex-col justify-between rounded-lg border border-ledger-ink/10 bg-ledger-canvas p-4"
                >
                  <div>
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-ledger-ink">{proj.name}</h3>
                        <p className="mt-0.5 text-xs text-ledger-muted">{proj.tagline}</p>
                      </div>
                      <div className="flex items-center gap-2 font-mono text-[11px]">
                        {repoHref && (
                          <a
                            href={repoHref}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 rounded border border-ledger-ink/15 bg-ledger-surface px-2 py-0.5 text-ledger-ink hover:bg-ledger-low"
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
                            className="inline-flex items-center gap-1 rounded border border-ledger-ink/15 bg-ledger-surface px-2 py-0.5 text-ledger-ink hover:bg-ledger-low"
                          >
                            <ExternalLink className="h-3 w-3" />
                            Live
                          </a>
                        )}
                      </div>
                    </div>
                    {proj.highlights.length > 0 && (
                      <ul className="mt-2.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-ledger-ink/90">
                        {proj.highlights.map((h, hIdx) => (
                          <li key={hIdx}>{h}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                  {proj.technologies.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5 border-t border-ledger-ink/8 pt-2.5">
                      {proj.technologies.map((tech) => (
                        <span
                          key={tech}
                          className="rounded bg-ledger-mid px-2 py-0.5 font-mono text-[11px] text-ledger-ink"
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
        <section className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-6">
          <h2 className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
            Research Papers & Technical PDFs
          </h2>
          <div className="mt-4 divide-y divide-ledger-ink/8 rounded-lg border border-ledger-ink/10">
            {paperDocs.map((doc) => {
              const dlHref = sanitizeExternalHref(doc.download_url);
              return (
                <div
                  key={doc.id}
                  className="flex items-center justify-between gap-3 bg-ledger-canvas/60 px-4 py-3"
                >
                  <div className="flex items-center gap-3">
                    <FileText className="h-4 w-4 text-ledger-muted" />
                    <div>
                      <div className="text-sm font-semibold text-ledger-ink">{doc.title}</div>
                      <div className="mt-0.5 font-mono text-[11px] uppercase tracking-wider text-ledger-muted">
                        {doc.source_type.replaceAll("_", " ")}
                        {doc.linked_project_name ? ` • ${doc.linked_project_name}` : ""}
                      </div>
                    </div>
                  </div>
                  {dlHref && (
                    <a
                      href={dlHref}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 rounded-md border border-ledger-ink/15 bg-ledger-surface px-2.5 py-1 font-mono text-xs font-medium text-ledger-ink hover:bg-ledger-low"
                    >
                      <Download className="h-3 w-3" />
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
        (profile.publications_or_achievements && profile.publications_or_achievements.length > 0)) && (
        <section className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-6">
          <h2 className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
            Education & Achievements
          </h2>
          {profile.education && profile.education.length > 0 && (
            <div className="mt-4 space-y-3">
              {profile.education.map((edu, idx) => (
                <div key={`${edu.institution}-${idx}`} className="flex items-baseline justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-ledger-ink">{edu.degree}</div>
                    <div className="text-xs text-ledger-muted">{edu.institution}</div>
                  </div>
                  <span className="font-mono text-xs tabular-nums text-ledger-muted">{edu.period}</span>
                </div>
              ))}
            </div>
          )}
          {profile.publications_or_achievements &&
            profile.publications_or_achievements.length > 0 && (
              <ul className="mt-4 list-disc space-y-1.5 border-t border-ledger-ink/10 pl-4 pt-3 text-sm text-ledger-ink/90">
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
