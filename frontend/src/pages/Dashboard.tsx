import { Link } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  BadgeCheck,
  BriefcaseBusiness,
  Building2,
  CheckCircle2,
  Clock,
  Database,
  Download,
  FileText,
  Gauge,
  Layers,
  Lightbulb,
  ListChecks,
  Map as MapIcon,
  MessageSquareText,
  Sparkles,
  Star,
  Target,
  Trash2,
  TrendingUp,
  UserRound,
  XCircle,
} from "lucide-react";
import { api } from "../api";
import {
  Badge,
  Button,
  Callout,
  Card,
  CardHead,
  EmptyState,
  ErrorBanner,
  ProgressBar,
  ScoreRing,
  Skeleton,
  toneForScore,
  useAsync,
} from "../ui";
import { PALETTE } from "../theme";
import { timeAgo } from "../format";

const ACTION_ICONS: Record<string, React.ReactNode> = {
  resume: <FileText />,
  quality: <Gauge />,
  gap: <ListChecks />,
  roadmap: <MapIcon />,
  discovery: <MessageSquareText />,
  job: <Target />,
  profile: <UserRound />,
  studio: <Sparkles />,
  industry: <Building2 />,
};
const ACTION_TONES: Record<string, string> = {
  resume: "tone-indigo", quality: "tone-teal", gap: "tone-violet", roadmap: "tone-teal", discovery: "tone-cyan",
  job: "tone-amber", profile: "tone-indigo", studio: "tone-violet", industry: "tone-cyan",
};

const ACTIVITY_META: Record<string, { icon: React.ReactNode; tone: string }> = {
  resume_uploaded: { icon: <FileText />, tone: "tone-indigo" },
  resume_created: { icon: <FileText />, tone: "tone-indigo" },
  resume_exported: { icon: <Download />, tone: "tone-slate" },
  resume_version_activated: { icon: <Layers />, tone: "tone-indigo" },
  master_resume_set: { icon: <Star />, tone: "tone-indigo" },
  resume_deleted: { icon: <Trash2 />, tone: "tone-slate" },
  job_added: { icon: <BriefcaseBusiness />, tone: "tone-amber" },
  job_matched: { icon: <Target />, tone: "tone-amber" },
  job_deleted: { icon: <Trash2 />, tone: "tone-slate" },
  gap_analysis: { icon: <ListChecks />, tone: "tone-violet" },
  roadmap_created: { icon: <MapIcon />, tone: "tone-teal" },
  roadmap_progress: { icon: <CheckCircle2 />, tone: "tone-green" },
  discovery_started: { icon: <MessageSquareText />, tone: "tone-cyan" },
  discovery_answered: { icon: <MessageSquareText />, tone: "tone-cyan" },
  proposal_approved: { icon: <CheckCircle2 />, tone: "tone-green" },
  proposal_rejected: { icon: <XCircle />, tone: "tone-slate" },
  evidence_added: { icon: <Database />, tone: "tone-violet" },
  evidence_updated: { icon: <Database />, tone: "tone-violet" },
  evidence_deleted: { icon: <Trash2 />, tone: "tone-slate" },
  profile_updated: { icon: <UserRound />, tone: "tone-indigo" },
  profile_imported: { icon: <UserRound />, tone: "tone-indigo" },
  studio_generated: { icon: <Sparkles />, tone: "tone-violet" },
  studio_applied: { icon: <CheckCircle2 />, tone: "tone-green" },
};

function actionIcon(kind: string) {
  return ACTION_ICONS[kind] || <Sparkles />;
}
function actionTone(kind: string) {
  return ACTION_TONES[kind] || "tone-indigo";
}
function activityMeta(kind: string) {
  return ACTIVITY_META[kind] || { icon: <Activity />, tone: "tone-slate" };
}

function DashboardSkeleton() {
  return (
    <div className="stack-lg" aria-busy="true" aria-label="Loading dashboard">
      <div className="stack-sm">
        <Skeleton width={120} height={12} />
        <Skeleton width={320} height={30} />
        <Skeleton width={520} height={14} style={{ maxWidth: "100%" }} />
      </div>
      <Skeleton height={228} radius={20} />
      <div className="kpi-grid">
        {[0, 1, 2, 3].map((i) => (
          <div className="kpi-card" key={i}>
            <div className="kpi-top"><Skeleton width={110} height={12} /><Skeleton width={34} height={34} radius={10} /></div>
            <Skeleton width={90} height={28} />
            <Skeleton width="80%" height={12} />
          </div>
        ))}
      </div>
      <div className="dash-layout">
        <div className="stack-lg">
          <Card><Skeleton width={200} height={16} /><div className="stack-sm mt-3">{[0, 1, 2].map((i) => <Skeleton key={i} height={58} radius={12} />)}</div></Card>
          <Card><Skeleton width={220} height={16} /><Skeleton height={150} radius={12} style={{ marginTop: 16 }} /></Card>
        </div>
        <div className="stack-lg">
          <Card><Skeleton width={180} height={16} /><Skeleton height={170} radius={12} style={{ marginTop: 16 }} /></Card>
          <Card><Skeleton width={150} height={16} /><Skeleton height={110} radius={12} style={{ marginTop: 16 }} /></Card>
        </div>
      </div>
    </div>
  );
}

export default function Dashboard() {
  const { data, loading, error, reload } = useAsync(() => api.get("/dashboard"), []);
  if (loading && !data) return <DashboardSkeleton />;
  if (error && !data) return <ErrorBanner message={error} onRetry={reload} />;
  if (!data) return null;

  const d = data;
  const completeness = d.profile.completeness;
  const quality = d.resume.quality;
  const stats = d.resume.stats;
  const overview = d.match_overview || { has_matches: false, jobs_matched: 0, average_score: null, best: null, distribution: { strong: 0, good: 0, moderate: 0, low: 0 } };
  const gap = d.gap || { available: false };
  const rawName: string = d.greeting_name || "";
  // Imported resume headers are often ALL CAPS — present the greeting in title case.
  const displayName = rawName && rawName === rawName.toUpperCase() ? rawName.charAt(0) + rawName.slice(1).toLowerCase() : rawName;
  const name = displayName ? `, ${displayName}` : "";
  const firstTarget = d.targets.industries[0]?.name || null;
  const firstTitle = d.targets.job_titles[0] || null;
  const positioning = d.profile.current_title
    ? `Positioning ${d.profile.current_title}${d.profile.years_experience ? ` · ${d.profile.years_experience} years of experience` : ""}${firstTitle || firstTarget ? ` toward ${firstTitle || firstTarget}` : " toward your next role"}.`
    : "Build a structured, evidence-backed picture of your experience and turn it into a clear plan for your next move.";

  const qualityTone = toneForScore(quality?.score);
  const completenessTone = completeness.percent >= 80 ? "green" : completeness.percent >= 50 ? "teal" : completeness.percent >= 25 ? "amber" : "rose";
  const totalEvidence = d.evidence.total;
  const verifiedShare = totalEvidence ? Math.round((d.evidence.verified / totalEvidence) * 100) : 0;
  const dist = overview.distribution || { strong: 0, good: 0, moderate: 0, low: 0 };
  const distRows: Array<{ key: string; label: string; count: number; tone: "green" | "teal" | "amber" | "rose" }> = [
    { key: "strong", label: "Strong (80+)", count: dist.strong || 0, tone: "green" },
    { key: "good", label: "Good (65–79)", count: dist.good || 0, tone: "teal" },
    { key: "moderate", label: "Moderate (50–64)", count: dist.moderate || 0, tone: "amber" },
    { key: "low", label: "Low (<50)", count: dist.low || 0, tone: "rose" },
  ];
  const topAction = d.recommended_actions[0];
  const gapCounts = gap.counts || {};

  return (
    <div className="stack-lg">
      {/* Page heading */}
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="page-eyebrow"><Sparkles size={13} /> Dashboard</div>
          <h1 className="page-title">Welcome back{name}</h1>
          <p className="page-sub">Your career intelligence at a glance — resume strength, job compatibility, skills gaps, targets and next steps.</p>
        </div>
        <div className="page-actions">
          <Link to="/studio"><Button><Sparkles /> Open Resume Studio</Button></Link>
          <Link to="/resume"><Button variant="primary"><FileText /> {d.resume.has_resume ? "Manage resume" : "Upload resume"}</Button></Link>
        </div>
      </div>

      {!d.resume.has_resume && (
        <Callout kind="info">
          <strong>Start with your resume.</strong> Upload a PDF, DOCX or TXT file (or build one from your profile) to unlock quality analysis, evidence-backed extraction, job matching and tailoring.
        </Callout>
      )}

      {/* Career snapshot */}
      <section className="snapshot" aria-label="Career snapshot">
        <div className="snapshot-inner">
          <div>
            <div className="snapshot-eyebrow"><Sparkles size={13} /> AI Career Intelligence Platform</div>
            <h2 className="snapshot-title">Your experience. Your next evolution.</h2>
            <p className="snapshot-text">{positioning}</p>
            <div className="snapshot-stats">
              <div>
                <div className="snapshot-stat-value">{completeness.percent}%</div>
                <div className="snapshot-stat-label">Profile completeness</div>
              </div>
              <div className="snapshot-stat-sep" aria-hidden />
              <div>
                <div className="snapshot-stat-value">{quality ? `${quality.score} · ${quality.grade}` : "—"}</div>
                <div className="snapshot-stat-label">Resume quality</div>
              </div>
              <div className="snapshot-stat-sep" aria-hidden />
              <div>
                <div className="snapshot-stat-value">{overview.has_matches ? overview.best?.overall_score ?? "—" : "—"}</div>
                <div className="snapshot-stat-label">Best job compatibility</div>
              </div>
              <div className="snapshot-stat-sep" aria-hidden />
              <div>
                <div className="snapshot-stat-value">{totalEvidence}</div>
                <div className="snapshot-stat-label">Evidence items banked</div>
              </div>
            </div>
            <div className="snapshot-actions">
              {topAction ? (
                <Link to={topAction.route}><Button className="btn-on-dark" size="lg">{topAction.kind === "resume" ? "Upload your resume" : "Next recommended action"} <ArrowRight /></Button></Link>
              ) : (
                <Link to="/resume"><Button className="btn-on-dark" size="lg">{d.resume.has_resume ? "Review resume intelligence" : "Upload your resume"} <ArrowRight /></Button></Link>
              )}
              <Link to="/jobs"><Button className="btn-ghost-on-dark" size="lg"><Target /> Check a job match</Button></Link>
            </div>
          </div>
          <div className="snapshot-panel">
            <ScoreRing score={quality?.score ?? null} size={112} stroke={10} label="Quality" tone={quality ? qualityTone : "slate"} />
            <div style={{ minWidth: 0 }}>
              <div className="snapshot-panel-title">Resume quality</div>
              <div className="snapshot-panel-grade">{quality ? `${quality.grade} · ${quality.grade_label}` : "Not analyzed yet"}</div>
              <div className="snapshot-panel-text">{quality ? quality.verdict : "Upload a resume to get your Futurionyx quality breakdown."}</div>
            </div>
          </div>
        </div>
      </section>

      {/* KPI tiles */}
      <section className="kpi-grid" aria-label="Key metrics">
        <Link to="/profile" className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Profile completeness</span>
            <span className="kpi-icon tone-indigo"><UserRound /></span>
          </div>
          <div className="kpi-value">{completeness.percent}<small>/ 100</small></div>
          <ProgressBar value={completeness.percent} tone={completenessTone} size="thin" />
          <div className="kpi-foot">{completeness.next_steps?.[0] ? `Next: ${completeness.next_steps[0].label}` : "Your profile is complete. Keep it current."}</div>
        </Link>

        <Link to="/resume" className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Resume quality</span>
            <span className="kpi-icon tone-teal"><Gauge /></span>
          </div>
          <div className="kpi-value">{quality ? quality.score : "—"}{quality && <small>/ 100</small>}</div>
          <ProgressBar value={quality ? quality.score : 0} tone={qualityTone === "slate" || qualityTone === "neutral" || qualityTone === "violet" ? "indigo" : qualityTone} size="thin" />
          <div className="kpi-foot">{quality ? `${quality.grade} · ${quality.grade_label} · ${stats?.role_count ?? 0} role(s), ${stats?.bullet_count ?? 0} bullets` : "Upload a resume to score its quality."}</div>
        </Link>

        <Link to="/jobs" className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Job compatibility</span>
            <span className="kpi-icon tone-amber"><Target /></span>
          </div>
          <div className="kpi-value">{overview.has_matches ? overview.best?.overall_score ?? "—" : "—"}{overview.has_matches && <small>/ 100 best</small>}</div>
          <ProgressBar value={overview.has_matches ? overview.best?.overall_score ?? 0 : 0} tone={overview.has_matches ? toneForScore(overview.best?.overall_score) === "green" ? "green" : toneForScore(overview.best?.overall_score) === "teal" ? "teal" : toneForScore(overview.best?.overall_score) === "amber" ? "amber" : "rose" : "indigo"} size="thin" />
          <div className="kpi-foot">{overview.has_matches && overview.best ? `Best: ${overview.best.title} · ${overview.best.employer}` : "No matched jobs yet — analyse a job description."}</div>
        </Link>

        <Link to="/discovery?tab=bank" className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Evidence bank</span>
            <span className="kpi-icon tone-violet"><Database /></span>
          </div>
          <div className="kpi-value">{totalEvidence}<small>items</small></div>
          <ProgressBar value={verifiedShare} tone="teal" size="thin" />
          <div className="kpi-foot">{d.evidence.verified} verified by you{d.evidence.pending_proposals > 0 ? ` · ${d.evidence.pending_proposals} proposal${d.evidence.pending_proposals === 1 ? "" : "s"} awaiting review` : " · no pending proposals"}</div>
        </Link>
      </section>

      {/* Main dashboard grid */}
      <div className="dash-layout">
        {/* Left column */}
        <div className="stack-lg" style={{ minWidth: 0 }}>
          {/* Recommended next actions */}
          <Card>
            <CardHead
              title="Recommended next actions"
              sub="Prioritised from your profile, resume, evidence and targets. These update as your data changes."
              icon={<Sparkles size={17} color={PALETTE.indigo600} />}
            />
            {d.recommended_actions.length === 0 ? (
              <EmptyState icon={<Lightbulb />} title="You're all caught up" description="Add new evidence, a target role or a job description to unlock fresh recommendations." />
            ) : (
              <div className="stack-sm">
                {d.recommended_actions.map((a: any, idx: number) => (
                  <div key={`${a.route}-${idx}`} className={`action-row ${idx === 0 ? "priority" : ""}`}>
                    <div className={`action-icon ${actionTone(a.kind)}`}>{actionIcon(a.kind)}</div>
                    <div className="grow">
                      <div className="action-title">{a.title}</div>
                      <div className="action-desc">{a.description}</div>
                    </div>
                    <Link to={a.route} aria-label={`Open: ${a.title}`}>
                      <Button size="sm" variant={idx === 0 ? "primary" : "secondary"}>Open <ArrowRight /></Button>
                    </Link>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {/* Resume quality overview */}
          <Card>
            <CardHead
              title="Resume quality overview"
              sub={quality ? quality.verdict : "No quality report yet."}
              icon={<Gauge size={17} color={PALETTE.teal} />}
              actions={d.resume.master_resume && <Link to="/resume"><Button size="sm">Full report <ArrowRight /></Button></Link>}
            />
            {quality ? (
              <>
                <div className="row" style={{ alignItems: "center", gap: 20, marginBottom: 16 }}>
                  <ScoreRing score={quality.score} size={100} stroke={9} label={quality.grade} />
                  <div className="grow" style={{ minWidth: 200 }}>
                    <div className="row" style={{ gap: 7 }}>
                      <Badge tone={qualityTone}>{quality.grade} · {quality.grade_label}</Badge>
                      <span className="muted small">{d.resume.master_resume?.title}{d.resume.master_resume?.version_count > 1 ? ` · ${d.resume.master_resume.version_count} versions` : ""}</span>
                    </div>
                    <p className="muted small mt-2" style={{ maxWidth: 560 }}>{quality.disclaimer}</p>
                  </div>
                </div>
                <div className="grid grid-2" style={{ gap: "10px 24px" }}>
                  {quality.dimensions.map((dim: any) => (
                    <div key={dim.key}>
                      <div className="between small" style={{ marginBottom: 4 }}>
                        <span style={{ fontWeight: 550 }}>{dim.label}</span>
                        <span className="muted tiny">{dim.score}/{dim.max_score}</span>
                      </div>
                      <ProgressBar value={dim.percent} tone={dim.percent >= 80 ? "green" : dim.percent >= 55 ? "teal" : dim.percent >= 35 ? "amber" : "rose"} size="thin" />
                    </div>
                  ))}
                </div>
                {quality.top_findings?.length > 0 && (
                  <div className="stack-sm mt-3">
                    {quality.top_findings.slice(0, 2).map((f: any, i: number) => (
                      <div className="callout callout-warn" key={i}>
                        <Lightbulb size={15} />
                        <div><strong>{f.dimension_label}:</strong> {f.issue} {f.action}</div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <EmptyState icon={<FileText />} title="No resume analyzed yet" description="Upload your resume to get a detailed, evidence-backed quality report." action={<Link to="/resume"><Button variant="primary">Upload resume</Button></Link>} />
            )}
          </Card>

          {/* Recent job matches */}
          <Card>
            <CardHead
              title="Recent job matches"
              sub="Job-specific compatibility, explained dimension by dimension."
              icon={<BriefcaseBusiness size={17} color={PALETTE.amber} />}
              actions={<Link to="/jobs"><Button size="sm">All jobs <ArrowRight /></Button></Link>}
            />
            {d.recent_matches.length === 0 ? (
              <EmptyState icon={<BriefcaseBusiness />} title="No job matches yet" description="Paste a job description or search live job boards to see how your evidence lines up." action={<Link to="/jobs"><Button variant="primary">Analyse a job</Button></Link>} />
            ) : (
              <div className="stack-sm">
                {d.recent_matches.map((m: any) => (
                  <Link to={`/jobs?job=${m.job_id}`} key={m.match_id} className="action-row" style={{ alignItems: "center" }}>
                    <ScoreRing score={m.overall_score} size={50} stroke={5} />
                    <div className="grow" style={{ minWidth: 0 }}>
                      <div className="strong" style={{ fontSize: 13.8 }}>{m.title}</div>
                      <div className="muted small">{m.employer}{m.location ? ` · ${m.location}` : ""}</div>
                      {m.missing_required?.length > 0 && (
                        <div className="row mt-1" style={{ gap: 5 }}>
                          {m.missing_required.slice(0, 3).map((s: string) => <Badge key={s} tone="amber">Missing: {s}</Badge>)}
                        </div>
                      )}
                    </div>
                    <div className="right" style={{ flex: "none" }}>
                      <Badge tone={toneForScore(m.overall_score)}>{m.label}</Badge>
                      <div className="tiny faint mt-1">{timeAgo(m.created_at)}</div>
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </Card>

          {/* Recent activity */}
          <Card>
            <CardHead title="Recent activity" sub="Your latest actions in Futurionyx" icon={<Clock size={17} color={PALETTE.textSecondary} />} />
            {d.recent_activity.length === 0 ? (
              <div className="muted small">Nothing yet — your uploads, matches, discovery answers and edits will appear here.</div>
            ) : (
              <div className="timeline has-icons">
                {d.recent_activity.slice(0, 7).map((a: any) => {
                  const meta = activityMeta(a.kind);
                  return (
                    <div className="timeline-item" key={a.id}>
                      <span className={`timeline-icon ${meta.tone}`} aria-hidden>{meta.icon}</span>
                      <div className="strong small" style={{ fontSize: 13 }}>{a.title}</div>
                      {a.detail && <div className="muted small clamp-2">{a.detail}</div>}
                      <div className="tiny faint">{timeAgo(a.created_at)}</div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>

        {/* Right column */}
        <div className="stack-lg" style={{ minWidth: 0 }}>
          {/* Job compatibility overview */}
          <Card>
            <CardHead title="Job compatibility overview" sub="Latest compatibility score for each saved job." icon={<Target size={17} color={PALETTE.indigo600} />} />
            {overview.has_matches && overview.best ? (
              <div className="stack-sm">
                <Link to={`/jobs?job=${overview.best.job_id}`} className="compat-best">
                  <ScoreRing score={overview.best.overall_score} size={72} stroke={7} label="Best" />
                  <div className="grow" style={{ minWidth: 0 }}>
                    <div className="tiny faint" style={{ fontWeight: 700, letterSpacing: ".07em", textTransform: "uppercase" }}>Best match</div>
                    <div className="strong" style={{ fontSize: 13.8, marginTop: 2 }}>{overview.best.title}</div>
                    <div className="muted small">{overview.best.employer}{overview.best.location ? ` · ${overview.best.location}` : ""}</div>
                    <div className="row mt-1" style={{ gap: 5 }}><Badge tone={toneForScore(overview.best.overall_score)}>{overview.best.label}</Badge></div>
                  </div>
                  <ArrowUpRight size={16} color={PALETTE.textSecondary} aria-hidden />
                </Link>
                <div className="mt-1">
                  <div className="between small" style={{ marginBottom: 5 }}>
                    <span className="muted">Average across {overview.jobs_matched} matched job{overview.jobs_matched === 1 ? "" : "s"}</span>
                    <span className="strong">{overview.average_score} / 100</span>
                  </div>
                  <ProgressBar value={overview.average_score || 0} tone={overview.average_score >= 80 ? "green" : overview.average_score >= 65 ? "teal" : overview.average_score >= 50 ? "amber" : "rose"} />
                </div>
                <div className="compat-dist mt-1">
                  {distRows.map((row) => (
                    <div className="compat-dist-row" key={row.key}>
                      <span>{row.label}</span>
                      <ProgressBar value={overview.jobs_matched ? (row.count / overview.jobs_matched) * 100 : 0} tone={row.tone} />
                      <span className="right strong" style={{ color: "var(--slate-700)" }}>{row.count}</span>
                    </div>
                  ))}
                </div>
                <div className="between mt-1">
                  <span className="tiny faint">Updated {timeAgo(overview.latest_at)}</span>
                  <Link to="/jobs" className="btn-link small">Open Job Matching <ArrowRight size={13} /></Link>
                </div>
              </div>
            ) : (
              <EmptyState icon={<Target />} title="No compatibility data yet" description="Add a job description or search live listings to see an explainable compatibility report." action={<Link to="/jobs"><Button size="sm" variant="primary">Analyse a job</Button></Link>} />
            )}
          </Card>

          {/* Targets */}
          <Card>
            <CardHead title="Targets" sub="What you are aiming for" icon={<BadgeCheck size={17} color={PALETTE.indigo600} />} actions={<Link to="/profile"><Button size="sm" variant="ghost">Edit</Button></Link>} />
            {d.targets.industries.length === 0 && d.targets.job_titles.length === 0 ? (
              <EmptyState icon={<Building2 />} title="No targets set" description="Choose target industries and job titles to personalise gap analysis, roadmaps and tailoring." action={<Link to="/profile"><Button variant="primary" size="sm">Set targets</Button></Link>} />
            ) : (
              <div className="stack-sm">
                <div>
                  <div className="section-label mb-1">Industries</div>
                  <div className="row">{d.targets.industries.length ? d.targets.industries.map((i: any) => <Badge key={i.id} tone="indigo">{i.name}</Badge>) : <span className="muted small">None selected</span>}</div>
                </div>
                <div>
                  <div className="section-label mb-1">Job titles</div>
                  <div className="row">{d.targets.job_titles.length ? d.targets.job_titles.map((t: string) => <span className="chip" key={t}>{t}</span>) : <span className="muted small">None added</span>}</div>
                </div>
              </div>
            )}
          </Card>

          {/* Skills gap overview */}
          <Card>
            <CardHead
              title="Skills gap overview"
              sub={gap.available ? gap.target?.label : "Compare your evidence with a target role."}
              icon={<ListChecks size={17} color={PALETTE.violet} />}
              actions={gap.available && <Link to="/gaps"><Button size="sm" variant="ghost">Open</Button></Link>}
            />
            {gap.available ? (
              <div className="stack-sm">
                <div className="row" style={{ gap: 14, alignItems: "center" }}>
                  <ScoreRing score={gap.readiness_score} size={78} stroke={8} label="Ready" />
                  <div className="grow" style={{ minWidth: 0 }}>
                    <div className="row" style={{ gap: 6 }}>
                      <Badge tone={gap.readiness_level === "strong" ? "green" : gap.readiness_level === "good" ? "teal" : gap.readiness_level === "building" ? "amber" : "rose"}>{(gap.readiness_level || "").replace(/^./, (c: string) => c.toUpperCase())} readiness</Badge>
                    </div>
                    <p className="muted small mt-1">{gap.readiness_summary}</p>
                  </div>
                </div>
                <div className="row" style={{ gap: 6 }}>
                  <span className="pill" style={{ padding: "3px 9px", fontSize: 11.8 }}>{gapCounts.required_have ?? 0} evidenced</span>
                  <span className="pill" style={{ padding: "3px 9px", fontSize: 11.8 }}>{gapCounts.required_transferable ?? 0} transferable</span>
                  <span className="pill" style={{ padding: "3px 9px", fontSize: 11.8 }}>{gapCounts.required_missing ?? 0} essential gap{(gapCounts.required_missing ?? 0) === 1 ? "" : "s"}</span>
                </div>
                {gap.top_gaps?.length > 0 ? (
                  <div className="stack-sm" style={{ gap: 7 }}>
                    <div className="section-label">Priority gaps</div>
                    {gap.top_gaps.slice(0, 3).map((g: any) => (
                      <div key={g.skill} className="between" style={{ alignItems: "flex-start" }}>
                        <span className="strong small">{g.skill}</span>
                        <Badge tone="amber">Not yet evidenced</Badge>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="callout callout-success"><CheckCircle2 size={15} /><div>No essential gaps found for this target. Focus on optional advantages and visible proof.</div></div>
                )}
                {gap.top_transferable?.length > 0 && (
                  <div className="tiny muted">
                    <strong>Transferable:</strong> {gap.top_transferable.slice(0, 3).map((t: any) => `${t.from} → ${t.skill}`).join(" · ")}
                  </div>
                )}
                <div className="row mt-1">
                  <Link to="/gaps" className="btn-link small">Full gap analysis <ArrowRight size={13} /></Link>
                  <Link to="/planner" className="btn-link small" style={{ marginLeft: "auto" }}>Build transition plan <ArrowRight size={13} /></Link>
                </div>
              </div>
            ) : (
              <EmptyState icon={<ListChecks />} title="No gap analysis yet" description="Compare your evidence with any industry or role to see essential gaps and transferable strengths." action={<Link to="/gaps"><Button size="sm" variant="primary">Run gap analysis</Button></Link>} />
            )}
          </Card>

          {/* Career transition progress */}
          <Card>
            <CardHead title="Career transition progress" sub="Your 30/60/90-day plan" icon={<MapIcon size={17} color={PALETTE.teal} />} />
            {d.transition ? (
              <div className="stack-sm">
                <div className="strong" style={{ fontSize: 13.8 }}>{d.transition.target?.label}</div>
                <div className="between small">
                  <span className="muted">{d.transition.done} of {d.transition.total} actions complete</span>
                  <span className="strong">{d.transition.percent}%</span>
                </div>
                <ProgressBar value={d.transition.percent} tone={d.transition.percent >= 67 ? "green" : d.transition.percent >= 34 ? "teal" : "indigo"} size="lg" />
                {d.transition.current_phase ? (
                  <div className="evidence-box">
                    <div className="ev-label">Current phase</div>
                    <div><strong>{d.transition.current_phase.title}</strong> · {d.transition.current_phase.days}</div>
                  </div>
                ) : (
                  <div className="callout callout-success"><CheckCircle2 size={15} /><div>All planned actions are complete. Re-run your gap analysis to plan the next horizon.</div></div>
                )}
                <div className="row mt-1">
                  <Link to="/planner"><Button size="sm" variant="secondary">Continue plan <ArrowRight /></Button></Link>
                </div>
              </div>
            ) : (
              <EmptyState icon={<MapIcon />} title="No transition plan yet" description="Turn a gap analysis into a practical 30/60/90-day roadmap." action={<Link to="/planner"><Button size="sm" variant="primary">Build a plan</Button></Link>} />
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
