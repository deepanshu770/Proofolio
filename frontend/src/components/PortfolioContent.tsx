import { Download, ExternalLink, FileText, Github, Globe, Linkedin, Mail, MapPin } from "lucide-react";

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
    <div className="space-y-8">
      {/* Header */}
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-950 sm:text-3xl">
              {profile.full_name || portfolio.github_username}
            </h1>
            {profile.headline && (
              <p className="mt-1 text-base font-medium text-slate-700">{profile.headline}</p>
            )}
            <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-slate-500">
              {profile.location && (
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5" />
                  {profile.location}
                </span>
              )}
              {githubHref && (
                <a
                  href={githubHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-slate-700 hover:text-slate-950"
                >
                  <Github className="h-3.5 w-3.5" />
                  GitHub
                </a>
              )}
              {linkedinHref && (
                <a
                  href={linkedinHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-slate-700 hover:text-slate-950"
                >
                  <Linkedin className="h-3.5 w-3.5" />
                  LinkedIn
                </a>
              )}
              {websiteHref && (
                <a
                  href={websiteHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-slate-700 hover:text-slate-950"
                >
                  <Globe className="h-3.5 w-3.5" />
                  Website
                </a>
              )}
              {emailHref && (
                <a
                  href={emailHref}
                  className="inline-flex items-center gap-1 text-slate-700 hover:text-slate-950"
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
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 transition hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" />
              Resume PDF
            </a>
          )}
        </div>

        {profile.summary && (
          <p className="mt-5 border-t border-slate-100 pt-4 text-sm leading-relaxed text-slate-700">
            {profile.summary}
          </p>
        )}
      </section>

      {/* Skills */}
      {profile.skill_groups && profile.skill_groups.length > 0 && (
        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Technical Skills
          </h2>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {profile.skill_groups.map((grp, idx) => (
              <div key={`${grp.domain}-${idx}`} className="space-y-1.5">
                <div className="text-xs font-semibold text-slate-800">{grp.domain}</div>
                <div className="flex flex-wrap gap-1.5">
                  {grp.skills.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-700"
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
        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Experience
          </h2>
          <div className="mt-4 space-y-6">
            {profile.experience.map((exp, idx) => (
              <div
                key={`${exp.company}-${idx}`}
                className={idx > 0 ? "border-t border-slate-100 pt-5" : ""}
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-950">{exp.role}</h3>
                    <div className="text-xs font-medium text-slate-600">
                      {exp.company}
                      {exp.location ? ` • ${exp.location}` : ""}
                    </div>
                  </div>
                  <span className="font-mono text-xs text-slate-500">{exp.period}</span>
                </div>
                {exp.highlights.length > 0 && (
                  <ul className="mt-2.5 list-disc space-y-1 pl-4 text-sm text-slate-700">
                    {exp.highlights.map((h, hIdx) => (
                      <li key={hIdx}>{h}</li>
                    ))}
                  </ul>
                )}
                {exp.technologies.length > 0 && (
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {exp.technologies.map((tech) => (
                      <span
                        key={tech}
                        className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700"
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

      {/* Projects */}
      {profile.projects && profile.projects.length > 0 && (
        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Selected Projects
          </h2>
          <div className="mt-4 space-y-5">
            {profile.projects.map((proj, idx) => {
              const repoHref = sanitizeExternalHref(proj.repo_url);
              const liveHref = sanitizeExternalHref(proj.live_url);
              return (
                <div
                  key={`${proj.name}-${idx}`}
                  className={idx > 0 ? "border-t border-slate-100 pt-4" : ""}
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold text-slate-950">{proj.name}</h3>
                      <p className="text-xs text-slate-600">{proj.tagline}</p>
                    </div>
                    <div className="flex items-center gap-3 text-xs">
                      {repoHref && (
                        <a
                          href={repoHref}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 font-medium text-slate-700 hover:text-slate-950"
                        >
                          <Github className="h-3.5 w-3.5" />
                          Code
                        </a>
                      )}
                      {liveHref && (
                        <a
                          href={liveHref}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 font-medium text-slate-700 hover:text-slate-950"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                          Live
                        </a>
                      )}
                    </div>
                  </div>
                  {proj.highlights.length > 0 && (
                    <ul className="mt-2 list-disc space-y-1 pl-4 text-sm text-slate-700">
                      {proj.highlights.map((h, hIdx) => (
                        <li key={hIdx}>{h}</li>
                      ))}
                    </ul>
                  )}
                  {proj.technologies.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {proj.technologies.map((tech) => (
                        <span
                          key={tech}
                          className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700"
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
        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Research Papers & Technical PDFs
          </h2>
          <div className="mt-4 space-y-2.5">
            {paperDocs.map((doc) => {
              const dlHref = sanitizeExternalHref(doc.download_url);
              return (
                <div
                  key={doc.id}
                  className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50/70 px-3.5 py-2.5"
                >
                  <div className="flex items-center gap-2.5">
                    <FileText className="h-4 w-4 text-slate-500" />
                    <div>
                      <div className="text-sm font-medium text-slate-900">{doc.title}</div>
                      <div className="text-xs text-slate-500">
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
                      className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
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

      {/* Education & Publications */}
      {((profile.education && profile.education.length > 0) ||
        (profile.publications_or_achievements && profile.publications_or_achievements.length > 0)) && (
        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Education & Achievements
          </h2>
          {profile.education && profile.education.length > 0 && (
            <div className="mt-4 space-y-3">
              {profile.education.map((edu, idx) => (
                <div key={`${edu.institution}-${idx}`} className="flex justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-slate-900">{edu.degree}</div>
                    <div className="text-xs text-slate-600">{edu.institution}</div>
                  </div>
                  <span className="font-mono text-xs text-slate-500">{edu.period}</span>
                </div>
              ))}
            </div>
          )}
          {profile.publications_or_achievements &&
            profile.publications_or_achievements.length > 0 && (
              <ul className="mt-4 list-disc space-y-1 border-t border-slate-100 pl-4 pt-3 text-sm text-slate-700">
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
