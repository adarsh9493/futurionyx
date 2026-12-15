import { Link } from "react-router-dom";
import {
  ArrowRight,
  BadgeCheck,
  BriefcaseBusiness,
  Building2,
  CircleAlert,
  FileText,
  Gauge,
  Lightbulb,
  ListChecks,
  Map as MapIcon,
  MessageSquareText,
  Sparkles,
  Target,
  TrendingUp,
  UserRound,
} from "lucide-react";
import { api } from "../api";
import { Badge, Button, Callout, Card, CardHead, EmptyState, ErrorBanner, Loading, ProgressBar, ScoreRing, toneForScore, useAsync } from "../ui";
import { timeAgo } from "../format";

const ACTION_ICONS: Record<string, React.ReactNode> = {
  resume: <FileText />, quality: <Gauge />, gap: <ListChecks />, roadmap: <MapIcon />, discovery: <MessageSquareText />,
  job: <Target />, profile: <UserRound />, studio: <Sparkles />, industry: <Building2 />,
};

function ringTone(score: number | null | undefined) {
  return toneForScore(score);
}

export default function Dashboard() {
  const { data, loading, error, reload } = useAsync(() => api.get("/dashboard"), []);
  if (loading && !data) return <Loading label="Assembling your career dashboard…" />;
  if (error && !data) return <ErrorBanner message={error} onRetry={reload} />;
  if (!data) return null;

  const d = data;
  const completeness = d.profile.completeness;
  const quality = d.resume.quality;
  const name = d.greeting_name ? `, ${d.greeting_name}` : "";
  const recentMatchCount = d.recent_matches.length;

  return (
    <div className="stack-lg">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="page-eyebrow"><Sparkles size={13} /> Command center</div>
          <h1 className="page-title">Welcome back{name}</h1>
          <p className="page-sub">Your career intelligence at a glance — resume strength, target roles, evidence, matches and next steps.</p>
        </div>
        <div className="page-actions">
          <Link to="/resume"><Button variant="primary"><FileText /> Upload or manage resume</Button></Link>
          <Link to="/studio"><Button><Sparkles /> Open Resume Studio</Button></Link>
        </div>
      </div>

      {!d.resume.has_resume && (
        <Callout kind="info">
          <strong>Start with your resume.</strong> Upload a PDF, DOCX or TXT file (or build one from your profile) to unlock quality analysis, evidence-backed extraction, job matching and tailoring.
        </Callout>
      )}

      {/* Hero */}
      <section className="hero">
        <div className="grid grid-2-1" style={{ alignItems: "center", gap: 26 }}>
          <div>
            <div className="hero-eyebrow"><Sparkles size={13} /> AI Career Intelligence Platform</div>
            <h2>Your experience. Your next evolution.</h2>
            <p className="mt-2" style={{ maxWidth: 560, fontSize: 14 }}>
              {d.profile.current_title
                ? `Positioning ${d.profile.current_title}${d.profile.years_experience ? ` · ${d.profile.years_experience} years of experience` : ""} toward ${d.targets.job_titles[0] || d.targets.industries[0]?.name || "your next role"}.`
                : "Build a structured, evidence-backed picture of your experience and turn it into a clear plan for your next move."}
            </p>
            <div className="row mt-3" style={{ gap: 10 }}>
              <Link to={d.resume.has_resume ? "/resume" : "/resume"}>
                <Button variant="primary" size="lg">{d.resume.has_resume ? "Review resume intelligence" : "Upload your resume"} <ArrowRight /></Button>
              </Link>
              <Link to="/jobs">
                <Button variant="secondary" size="lg" style={{ background: "rgba(255,255,255,.1)", borderColor: "rgba(255,255,255,.22)", color: "#fff" }}><Target /> Check a job match</Button>
              </Link>
            </div>
            <div className="row mt-4" style={{ gap: 22 }}>
              <div>
                <div style={{ fontSize: 24, fontWeight: 800, fontFamily: "var(--font-display)" }}>{completeness.percent}%</div>
                <div style={{ fontSize: 12, color: "#aebbe6" }}>Profile completeness</div>
              </div>
              <div style={{ width: 1, height: 34, background: "rgba(255,255,255,.18)" }} />
              <div>
                <div style={{ fontSize: 24, fontWeight: 800, fontFamily: "var(--font-display)" }}>{quality ? `${quality.score} · ${quality.grade}` : "—"}</div>
                <div style={{ fontSize: 12, color: "#aebbe6" }}>Resume quality</div>
              </div>
              <div style={{ width: 1, height: 34, background: "rgba(255,255,255,.18)" }} />
              <div>
                <div style={{ fontSize: 24, fontWeight: 800, fontFamily: "var(--font-display)" }}>{d.evidence.total}</div>
                <div style={{ fontSize: 12, color: "#aebbe6" }}>Evidence items banked</div>
              </div>
            </div>
          </div>
          <div style={{ display: "flex", justifyContent: "center" }}>
            <div style={{ background: "rgba(255,255,255,.08)", border: "1px solid rgba(255,255,255,.14)", borderRadius: 22, padding: "18px 22px", display: "flex", alignItems: "center", gap: 18, backdropFilter: "blur(8px)" }}>
              <ScoreRing score={quality?.score ?? null} size={118} stroke={11} label="Quality" tone={quality ? ringTone(quality.score) : "slate"} />
              <div style={{ color: "#dbe3ff" }}>
                <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: ".12em", textTransform: "uppercase", color: "#a5b4fc" }}>Resume quality</div>
                <div style={{ fontFamily: "var(--font-display)", fontWeight: 800, fontSize: 20, color: "#fff", marginTop: 3 }}>{quality ? `${quality.grade} · ${quality.grade_label}` : "Not analyzed yet"}</div>
                <div style={{ fontSize: 12.4, color: "#b9c5ee", marginTop: 5, maxWidth: 210 }}>{quality ? quality.verdict : "Upload a resume to get your Futurionyx quality breakdown."}</div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Stat tiles */}
      <section className="grid grid-4">
        <Card pad={false} className="stat-tile">
          <div className="stat-icon tone-indigo"><UserRound /></div>
          <div>
            <div className="stat-value">{completeness.percent}%</div>
            <div className="stat-label">Profile completeness</div>
          </div>
        </Card>
        <Card pad={false} className="stat-tile">
          <div className="stat-icon tone-teal"><BadgeCheck /></div>
          <div>
            <div className="stat-value">{quality ? `${quality.score}` : "—"} <span style={{ fontSize: 14, color: "var(--muted)", fontWeight: 600 }}>{quality ? `/ 100 · ${quality.grade}` : ""}</span></div>
            <div className="stat-label">Resume quality score</div>
          </div>
        </Card>
        <Card pad={false} className="stat-tile">
          <div className="stat-icon tone-violet"><Lightbulb /></div>
          <div>
            <div className="stat-value">{d.evidence.total}</div>
            <div className="stat-label">Evidence items · {d.evidence.verified} verified</div>
          </div>
        </Card>
        <Card pad={false} className="stat-tile">
          <div className="stat-icon tone-amber"><Target /></div>
          <div>
            <div className="stat-value">{recentMatchCount}</div>
            <div className="stat-label">Recent job matches</div>
          </div>
        </Card>
      </section>

      <div className="grid grid-2-1">
        <div className="stack-lg">
          {/* Recommended actions */}
          <Card>
            <CardHead title="Recommended next actions" sub="Prioritised from your current profile, resume and evidence." icon={<TrendingUp size={17} color="#5b5bf0" />} />
            <div className="stack-sm">
              {d.recommended_actions.map((a: any, idx: number) => (
                <div key={idx} className="list-row" style={{ border: "1px solid var(--border)", borderRadius: 13, alignItems: "flex-start" }}>
                  <div className="stat-icon tone-indigo" style={{ width: 36, height: 36, borderRadius: 11 }}>{ACTION_ICONS[a.kind] || <Sparkles />}</div>
                  <div className="grow">
                    <div className="strong" style={{ fontSize: 13.8 }}>{a.title}</div>
                    <div className="muted small mt-1">{a.description}</div>
                  </div>
                  <Link to={a.route}><Button size="sm" variant="secondary">Go <ArrowRight /></Button></Link>
                </div>
              ))}
            </div>
          </Card>

          {/* Resume quality overview */}
          <Card>
            <CardHead
              title="Resume quality overview"
              sub={quality ? quality.verdict : "No quality report yet."}
              icon={<Gauge size={17} color="#0d9488" />}
              actions={d.resume.master_resume && <Link to="/resume"><Button size="sm">Open report <ArrowRight /></Button></Link>}
            />
            {quality ? (
              <>
                <div className="row" style={{ alignItems: "center", gap: 20, marginBottom: 14 }}>
                  <ScoreRing score={quality.score} size={96} label={quality.grade} />
                  <div className="grow stack-sm">
                    {quality.dimensions.slice(0, 4).map((dim: any) => (
                      <div key={dim.key}>
                        <div className="between small" style={{ marginBottom: 4 }}>
                          <span className="strong" style={{ fontWeight: 600 }}>{dim.label}</span>
                          <span className="muted">{dim.score}/{dim.max_score}</span>
                        </div>
                        <ProgressBar value={dim.percent} tone={dim.percent >= 80 ? "green" : dim.percent >= 55 ? "teal" : dim.percent >= 35 ? "amber" : "rose"} size="thin" />
                      </div>
                    ))}
                  </div>
                </div>
                {quality.top_findings?.length > 0 && (
                  <div className="stack-sm">
                    {quality.top_findings.slice(0, 2).map((f: any, i: number) => (
                      <div className="evidence-box" key={i}>
                        <div className="ev-label"><CircleAlert size={12} /> {f.dimension_label} · {f.severity}</div>
                        <div><strong>{f.issue}</strong> {f.action}</div>
                      </div>
                    ))}
                  </div>
                )}
                <div className="tiny faint mt-2">{quality.disclaimer}</div>
              </>
            ) : (
              <EmptyState icon={<FileText />} title="No resume analyzed yet" description="Upload your resume to get a detailed, evidence-backed quality report." action={<Link to="/resume"><Button variant="primary">Upload resume</Button></Link>} />
            )}
          </Card>

          {/* Recent matches */}
          <Card>
            <CardHead title="Recent job matches" sub="Job-specific compatibility, explained dimension by dimension." icon={<Target size={17} color="#d97706" />} actions={<Link to="/jobs"><Button size="sm">All jobs <ArrowRight /></Button></Link>} />
            {d.recent_matches.length === 0 ? (
              <EmptyState icon={<BriefcaseBusiness />} title="No job matches yet" description="Paste a job description or search live job boards to see how your evidence lines up." action={<Link to="/jobs"><Button variant="primary">Analyse a job</Button></Link>} />
            ) : (
              <div className="stack-sm">
                {d.recent_matches.map((m: any) => (
                  <Link to={`/jobs?job=${m.job_id}`} key={m.match_id} className="list-row" style={{ border: "1px solid var(--border)", borderRadius: 13 }}>
                    <ScoreRing score={m.overall_score} size={54} stroke={6} />
                    <div className="grow">
                      <div className="strong">{m.title}</div>
                      <div className="muted small">{m.employer}{m.location ? ` · ${m.location}` : ""}</div>
                      {m.missing_required?.length > 0 && (
                        <div className="row mt-1" style={{ gap: 5 }}>
                          {m.missing_required.slice(0, 3).map((s: string) => <Badge key={s} tone="amber">Missing: {s}</Badge>)}
                        </div>
                      )}
                    </div>
                    <div className="right">
                      <Badge tone={toneForScore(m.overall_score)}>{m.label}</Badge>
                      <div className="tiny faint mt-1">{timeAgo(m.created_at)}</div>
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </Card>
        </div>

        <div className="stack-lg">
          {/* Targets */}
          <Card>
            <CardHead title="Targets" sub="What you are aiming for" icon={<Target size={17} color="#5b5bf0" />} actions={<Link to="/profile"><Button size="sm" variant="ghost">Edit</Button></Link>} />
            {d.targets.industries.length === 0 && d.targets.job_titles.length === 0 ? (
              <EmptyState icon={<Building2 />} title="No targets set" description="Choose target industries and job titles to personalise gap analysis, roadmaps and tailoring." action={<Link to="/profile"><Button variant="primary" size="sm">Set targets</Button></Link>} />
            ) : (
              <div className="stack-sm">
                <div>
                  <div className="tiny faint mb-1" style={{ textTransform: "uppercase", letterSpacing: ".08em", fontWeight: 700 }}>Industries</div>
                  <div className="row">{d.targets.industries.length ? d.targets.industries.map((i: any) => <Badge key={i.id} tone="indigo">{i.name}</Badge>) : <span className="muted small">None selected</span>}</div>
                </div>
                <div>
                  <div className="tiny faint mb-1" style={{ textTransform: "uppercase", letterSpacing: ".08em", fontWeight: 700 }}>Job titles</div>
                  <div className="row">{d.targets.job_titles.length ? d.targets.job_titles.map((t: string) => <span className="chip" key={t}>{t}</span>) : <span className="muted small">None added</span>}</div>
                </div>
                {d.gap.available && (
                  <div className="evidence-box">
                    <div className="ev-label">Latest gap analysis</div>
                    <div>{d.gap.target?.label} · readiness <strong>{d.gap.readiness_score}%</strong></div>
                    <Link to="/gaps" className="btn-link small">Review gap analysis →</Link>
                  </div>
                )}
              </div>
            )}
          </Card>

          {/* Skills needing improvement */}
          <Card>
            <CardHead title="Skills needing improvement" sub={d.skills_needing_improvement[0]?.target ? `Toward ${d.skills_needing_improvement[0].target}` : "From your latest gap analysis"} icon={<ListChecks size={17} color="#7c3aed" />} />
            {d.skills_needing_improvement.length === 0 ? (
              <EmptyState icon={<ListChecks />} title="Nothing flagged yet" description="Run a skills gap analysis for a target industry to see which skills are worth strengthening." action={<Link to="/gaps"><Button size="sm" variant="primary">Run gap analysis</Button></Link>} />
            ) : (
              <div className="stack-sm">
                {d.skills_needing_improvement.map((s: any, i: number) => (
                  <div key={i} className="stack-sm" style={{ gap: 4 }}>
                    <div className="between">
                      <span className="strong" style={{ fontSize: 13.6 }}>{s.skill}</span>
                      <Badge tone={s.status === "essential gap" || s.status === "not yet evidenced" ? "amber" : "teal"}>{s.status}</Badge>
                    </div>
                    <div className="muted small">{s.why}</div>
                  </div>
                ))}
                <Link to="/gaps" className="btn-link small">See full skills gap analysis →</Link>
              </div>
            )}
          </Card>

          {/* Career transition progress */}
          <Card>
            <CardHead title="Career transition progress" sub="Your 30/60/90-day plan" icon={<MapIcon size={17} color="#0d9488" />} />
            {d.transition ? (
              <div className="stack-sm">
                <div className="strong" style={{ fontSize: 13.8 }}>{d.transition.target?.label}</div>
                <div className="between small"><span className="muted">{d.transition.done} of {d.transition.total} actions complete</span><span className="strong">{d.transition.percent}%</span></div>
                <ProgressBar value={d.transition.percent} tone={d.transition.percent >= 67 ? "green" : d.transition.percent >= 34 ? "teal" : "indigo"} size="lg" />
                {d.transition.current_phase && (
                  <div className="evidence-box">
                    <div className="ev-label">Current phase</div>
                    <div><strong>{d.transition.current_phase.title}</strong> · {d.transition.current_phase.days}</div>
                  </div>
                )}
                <Link to="/planner"><Button size="sm" variant="secondary">Continue plan <ArrowRight /></Button></Link>
              </div>
            ) : (
              <EmptyState icon={<MapIcon />} title="No transition plan yet" description="Turn a gap analysis into a practical 30/60/90-day roadmap." action={<Link to="/planner"><Button size="sm" variant="primary">Build a plan</Button></Link>} />
            )}
          </Card>

          {/* Recent activity */}
          <Card>
            <CardHead title="Recent activity" sub="Your latest actions in Futurionyx" icon={<MessageSquareText size={17} color="#64748b" />} />
            {d.recent_activity.length === 0 ? (
              <div className="muted small">Nothing yet — your uploads, matches, discovery answers and edits will appear here.</div>
            ) : (
              <div className="timeline">
                {d.recent_activity.map((a: any) => (
                  <div className="timeline-item" key={a.id}>
                    <div className="strong small" style={{ fontSize: 13 }}>{a.title}</div>
                    {a.detail && <div className="muted small">{a.detail}</div>}
                    <div className="tiny faint">{timeAgo(a.created_at)}</div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
