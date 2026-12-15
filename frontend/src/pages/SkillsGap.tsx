import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  BadgeCheck,
  BookOpen,
  BriefcaseBusiness,
  CheckCircle2,
  CircleAlert,
  Clock,
  ExternalLink,
  FolderGit2,
  GraduationCap,
  Info,
  Layers,
  Lightbulb,
  ListChecks,
  Map as MapIcon,
  RefreshCw,
  Sparkles,
  Target,
  TrendingUp,
  Wrench,
  XCircle,
} from "lucide-react";
import { api, errorMessage } from "../api";
import { Badge, Button, Callout, Card, CardHead, EmptyState, ErrorBanner, Field, Loading, ProgressBar, ScoreRing, useAsync, useToast, type Tone } from "../ui";
import { formatDate, sourceLabel, timeAgo } from "../format";
import { PALETTE } from "../theme";

function statusBadge(status: string): { tone: Tone; label: string } {
  if (status === "have") return { tone: "green", label: "You have this" };
  if (status === "transferable") return { tone: "violet", label: "Transferable foundation" };
  return { tone: "amber", label: "Not yet evidenced" };
}

function SkillRow({ e }: { e: any }) {
  const b = statusBadge(e.status);
  return (
    <div className="evidence-box" style={{ background: PALETTE.surface }}>
      <div className="between" style={{ alignItems: "flex-start" }}>
        <div className="row" style={{ gap: 7 }}>
          <span className="strong" style={{ fontSize: 13.6 }}>{e.skill}</span>
          {e.status === "have" && e.strength === "partial" && <Badge tone="teal">Inferred — confirm it</Badge>}
        </div>
        <Badge tone={b.tone}>{b.label}</Badge>
      </div>
      <div className="small muted mt-1">{e.explanation}</div>
      {e.bridges?.length > 0 && (
        <div className="stack-sm mt-2" style={{ gap: 5 }}>
          {e.bridges.map((br: any, i: number) => (
            <div key={i} className="small">
              <span className="chip" style={{ padding: "2px 8px", fontSize: 12 }}>{br.from_skill}</span>
              <ArrowRight size={12} style={{ verticalAlign: "middle", margin: "0 5px", color: PALETTE.indigo400 }} />
              <span className="strong" style={{ color: PALETTE.violetDark }}>{br.to_skill}</span>
              <span className="muted"> · {Math.round(br.strength * 100)}% credit — {br.why}</span>
            </div>
          ))}
        </div>
      )}
      {e.sources?.length > 0 && <div className="tiny faint mt-1">Source: {e.sources[0].source}{e.sources[0].detail ? ` — ${e.sources[0].detail}` : ""}</div>}
    </div>
  );
}

export default function SkillsGap() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const industriesRes = useAsync(() => api.get("/industries"), []);
  const profileRes = useAsync(() => api.get("/profile"), []);
  const reportsRes = useAsync(() => api.get("/career/gap-reports"), []);

  const [industryId, setIndustryId] = useState(params.get("industry") || "");
  const [role, setRole] = useState(params.get("role") || "");
  const [roles, setRoles] = useState<string[]>([]);
  const [report, setReport] = useState<any | null>(null);
  const [analysing, setAnalysing] = useState(false);
  const [loadingReport, setLoadingReport] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [building, setBuilding] = useState(false);
  const autoRan = useMemo(() => ({ done: false }), []);

  const industries = industriesRes.data?.industries || [];
  const profile = profileRes.data?.profile;

  // default target from profile / params
  useEffect(() => {
    if (industryId || !industries.length) return;
    const targets = profile?.target_industries || [];
    const first = industries.find((i: any) => targets.includes(i.id)) || industries[0];
    setIndustryId(first.id);
  }, [industries, profile, industryId]);

  // load the role list for the chosen industry
  useEffect(() => {
    if (!industryId) return;
    let cancelled = false;
    api
      .get(`/industries/${industryId}`)
      .then((d) => {
        if (cancelled) return;
        const list = (d.roles || []).map((r: any) => r.title);
        setRoles(list);
        if (role && !list.includes(role)) setRole("");
      })
      .catch(() => !cancelled && setRoles([]));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [industryId]);

  const runAnalysis = useCallback(
    async (indId: string, roleTitle: string, updateUrl = true) => {
      if (!indId) return;
      setAnalysing(true);
      setError(null);
      try {
        const res = await api.post("/career/gap-analysis", { industry_id: indId, role: roleTitle || null });
        setReport(res);
        reportsRes.reload();
        if (updateUrl) setParams(roleTitle ? { industry: indId, role: roleTitle } : { industry: indId });
      } catch (err) {
        setError(errorMessage(err));
      } finally {
        setAnalysing(false);
      }
    },
    [reportsRes, setParams]
  );

  // auto-run once if the URL already names an industry (e.g. arriving from Industry Intelligence)
  useEffect(() => {
    if (autoRan.done || !industryId || !params.get("industry")) return;
    autoRan.done = true;
    runAnalysis(industryId, params.get("role") || "");
  }, [industryId, params, runAnalysis, autoRan]);

  const loadReport = async (id: string) => {
    setLoadingReport(true);
    try {
      const res = await api.get(`/career/gap-reports/${id}`);
      setReport(res);
      setIndustryId(res.target.industry_id);
      setRole(res.target.role || "");
      setParams(res.target.role ? { industry: res.target.industry_id, role: res.target.role } : { industry: res.target.industry_id });
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setLoadingReport(false);
    }
  };

  const buildRoadmap = async () => {
    if (!report) return;
    setBuilding(true);
    try {
      const rm = await api.post("/career/roadmaps", { industry_id: report.target.industry_id, role: report.target.role || null });
      toast("Your 30/60/90-day transition plan is ready.", "success");
      navigate(`/planner?roadmap=${rm.id}`);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBuilding(false);
    }
  };

  const studioHref = report ? `/studio?target=industry&industry=${encodeURIComponent(report.target.industry_id)}${report.target.role ? `&role=${encodeURIComponent(report.target.role)}` : ""}` : "/studio";

  return (
    <div className="stack-lg">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="page-eyebrow"><ListChecks size={13} /> Skills Gap Analysis</div>
          <h1 className="page-title">What stands between you and your target?</h1>
          <p className="page-sub">Compare your recorded evidence — profile, active resume and verified experience — with a target industry or role. See what you already have, what transfers, what is genuinely missing, and how to close the gap without being discouraged by a job title.</p>
        </div>
      </div>

      <div className="grid grid-2-1" style={{ alignItems: "start" }}>
        <div className="stack-lg" style={{ minWidth: 0 }}>
          <Card>
            <div className="form-grid target-form">
              <Field label="Target industry">
                <select className="select" value={industryId} onChange={(e) => { setIndustryId(e.target.value); setRole(""); }}>
                  {industries.map((i: any) => <option key={i.id} value={i.id}>{i.name}</option>)}
                </select>
              </Field>
              <Field label="Target role" hint="Leave as general industry to analyse against industry-level expectations.">
                <select className="select" value={role} onChange={(e) => setRole(e.target.value)}>
                  <option value="">General industry (no specific role)</option>
                  {roles.map((r) => <option key={r} value={r}>{r}</option>)}
                </select>
              </Field>
              <Button variant="primary" size="lg" onClick={() => runAnalysis(industryId, role)} loading={analysing} disabled={!industryId}><ListChecks /> Analyse gaps</Button>
            </div>
            {error && <div className="mt-2"><ErrorBanner message={error} /></div>}
          </Card>

          {analysing && !report && <Card><Loading label="Comparing your evidence with the target profile…" /></Card>}

          {!report && !analysing && (
            <Card>
              <EmptyState
                icon={<Target />}
                title="Choose a target and run the analysis"
                description="You can analyse any industry and role in the catalog — even one far from your current title. The analysis separates essential gaps from optional advantages and highlights transferable skills you already have."
                action={<Button variant="primary" onClick={() => runAnalysis(industryId, role)} disabled={!industryId}><ListChecks /> Analyse {role || industries.find((i: any) => i.id === industryId)?.name || "target"}</Button>}
              />
            </Card>
          )}

          {loadingReport && <Card><Loading label="Loading saved gap report…" /></Card>}

          {report && (
            <>
              {/* Summary */}
              <Card>
                <div className="between" style={{ alignItems: "flex-start" }}>
                  <div className="grow">
                    <div className="page-eyebrow" style={{ marginBottom: 4 }}><Target size={13} /> Gap analysis · {formatDate(report.created_at)}</div>
                    <h2 style={{ fontSize: 21 }}>{report.target.label}</h2>
                    {report.target.role_description && <p className="muted small mt-1" style={{ maxWidth: 620 }}>{report.target.role_description}</p>}
                  </div>
                  <Badge tone={report.readiness_level === "strong" ? "green" : report.readiness_level === "good" ? "teal" : report.readiness_level === "building" ? "amber" : "rose"}>{report.readiness_level} readiness</Badge>
                </div>
                <div className="row mt-3" style={{ gap: 20, alignItems: "center" }}>
                  <ScoreRing score={report.readiness_score} size={124} stroke={10} label="Readiness" />
                  <div className="grow">
                    <p style={{ fontSize: 14, lineHeight: 1.6 }}>{report.readiness_summary}</p>
                    <div className="row mt-2" style={{ gap: 7 }}>
                      <Badge tone="green"><CheckCircle2 size={12} /> {report.counts.required_have} required skills evidenced</Badge>
                      <Badge tone="violet"><TrendingUp size={12} /> {report.counts.required_transferable} transferable</Badge>
                      <Badge tone="amber"><CircleAlert size={12} /> {report.counts.required_missing} essential gaps</Badge>
                      <Badge tone="neutral">{report.counts.preferred_missing} optional advantages missing</Badge>
                    </div>
                    <div className="tiny faint mt-2">{report.readiness_formula}</div>
                  </div>
                </div>
                <div className="row mt-3">
                  <Button variant="primary" size="lg" onClick={buildRoadmap} loading={building}><MapIcon /> Build my 30/60/90-day plan</Button>
                  <Link to={studioHref}><Button size="lg"><Sparkles /> Tailor my resume for this target</Button></Link>
                  <Button size="lg" variant="ghost" onClick={() => runAnalysis(industryId, role)} loading={analysing}><RefreshCw /> Re-run</Button>
                </div>
              </Card>

              {/* Transferable */}
              {(report.transferable_skills?.length > 0 || report.relevant_experience?.length > 0) && (
                <Card>
                  <CardHead title="Your transferable strengths" sub="What already counts toward this target — and why." icon={<TrendingUp size={17} color={PALETTE.indigo500} />} />
                  {report.transferable_skills?.length > 0 && (
                    <div className="stack-sm">
                      {report.transferable_skills.map((t: any, i: number) => (
                        <div key={i} className="evidence-box" style={{ background: PALETTE.violetSoft, borderColor: PALETTE.violetBorder }}>
                          <div className="row" style={{ gap: 6 }}>
                            <span className="chip" style={{ padding: "2px 8px", fontSize: 12 }}>{t.from_skill}</span>
                            <ArrowRight size={13} color={PALETTE.indigo400} />
                            <span className="strong small" style={{ color: PALETTE.violetDark }}>{t.to_skill}</span>
                            <Badge tone={t.importance === "essential" ? "violet" : "neutral"}>{t.importance}</Badge>
                            <Badge tone="neutral">{t.strength_label}</Badge>
                          </div>
                          <div className="small muted mt-1">{t.why}</div>
                        </div>
                      ))}
                    </div>
                  )}
                  {report.relevant_experience?.length > 0 && (
                    <>
                      <hr className="hr-soft" />
                      <div className="tiny faint mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Relevant existing experience from your resume & evidence</div>
                      <div className="stack-sm">
                        {report.relevant_experience.map((r: any, i: number) => (
                          <div key={i} className="evidence-box">
                            <div className="small" style={{ color: PALETTE.text }}>{r.text}</div>
                            <div className="tiny faint mt-1">{r.source} · relevance {r.relevance}%</div>
                          </div>
                        ))}
                      </div>
                    </>
                  )}
                </Card>
              )}

              {/* Essentials vs advantages */}
              <Card>
                <CardHead title="Essential skills for this target" sub="Required by the industry/role profile. Missing essentials are the priority — optional advantages come second." icon={<ListChecks size={17} color={PALETTE.indigo600} />} />
                <div className="stack-sm">
                  {report.required_skills.map((e: any, i: number) => <SkillRow e={e} key={i} />)}
                </div>
              </Card>

              <Card>
                <CardHead title="Optional advantages" sub="Preferred or nice-to-have. Valuable, but never worth delaying essential gaps for." icon={<Lightbulb size={17} color={PALETTE.warning} />} />
                {report.preferred_skills.length === 0 ? <div className="muted small">No preferred skills are defined for this target.</div> : (
                  <div className="grid grid-2" style={{ gap: 10 }}>
                    {report.preferred_skills.map((e: any, i: number) => <SkillRow e={e} key={i} />)}
                  </div>
                )}
              </Card>

              {/* Recommended technologies */}
              {report.recommended_technologies?.length > 0 && (
                <Card>
                  <CardHead title="Recommended technologies & tools" sub="Frequently used in this industry, not yet evidenced in your profile." icon={<Wrench size={17} color={PALETTE.teal} />} />
                  <div className="grid grid-2" style={{ gap: 10 }}>
                    {report.recommended_technologies.map((t: any) => (
                      <div key={t.name} className="evidence-box" style={{ background: PALETTE.surface }}>
                        <div className="strong small">{t.name}</div>
                        <div className="small muted mt-1">{t.why}</div>
                      </div>
                    ))}
                  </div>
                </Card>
              )}

              {/* Project ideas */}
              {report.project_ideas?.length > 0 && (
                <Card>
                  <CardHead title="Practical project ideas" sub="Portfolio evidence that makes your capability visible — especially valuable when changing industries." icon={<FolderGit2 size={17} color={PALETTE.indigo500} />} />
                  <div className="stack-sm">
                    {report.project_ideas.map((p: any, i: number) => (
                      <div key={i} className="evidence-box" style={{ background: PALETTE.surface }}>
                        <div className="between" style={{ alignItems: "flex-start" }}>
                          <div className="strong small">{p.title}</div>
                          {p.skill && <Badge tone="violet">Focus: {p.skill}</Badge>}
                        </div>
                        <div className="small mt-1">{p.description}</div>
                        <div className="small muted mt-1"><strong>Why it matters:</strong> {p.why_it_matters}</div>
                      </div>
                    ))}
                  </div>
                </Card>
              )}

              {/* Learning resources */}
              {report.learning_resources?.length > 0 && (
                <Card>
                  <CardHead title="Learning resources" sub="Curated starting points. Verify availability and cost with each provider — Futurionyx is not affiliated with them." icon={<BookOpen size={17} color={PALETTE.indigo600} />} />
                  <div className="stack">
                    {report.learning_resources.map((group: any) => (
                      <div key={group.skill}>
                        <div className="row mb-1" style={{ gap: 8 }}><span className="strong small">{group.skill}</span><span className="tiny faint">{group.why}</span></div>
                        <div className="grid grid-2" style={{ gap: 10 }}>
                          {group.resources.map((r: any) => (
                            <div key={r.url} className="evidence-box" style={{ background: PALETTE.surface }}>
                              <div className="between" style={{ alignItems: "flex-start" }}>
                                <div className="strong small">{r.title}</div>
                                <Badge tone={r.cost?.toLowerCase().includes("free") && !r.cost.toLowerCase().includes("paid") ? "green" : "amber"}>{r.cost}</Badge>
                              </div>
                              <div className="tiny muted mt-1">{r.provider} · {r.note}</div>
                              <a href={r.url} target="_blank" rel="noreferrer noopener" className="btn-link small" style={{ display: "inline-flex", alignItems: "center", gap: 4, marginTop: 5 }}>Open resource <ExternalLink size={12} /></a>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </Card>
              )}

              <div className="callout callout-neutral"><Info size={15} /><div>{report.disclaimer} <span className="faint">Source: {report.source_info?.label} · reviewed {report.source_info?.reviewed}.</span></div></div>
            </>
          )}
        </div>

        {/* Right rail */}
        <div className="stack-lg" style={{ position: "sticky", top: 84 }}>
          <Card>
            <CardHead title="Your targets" sub="From your profile" icon={<Target size={17} color={PALETTE.indigo600} />} />
            {profile?.target_industries?.length || profile?.target_job_titles?.length ? (
              <div className="stack-sm">
                <div className="row">{(profile?.target_industries || []).map((id: string) => <Badge key={id} tone="indigo">{industries.find((i: any) => i.id === id)?.name || id}</Badge>)}</div>
                <div className="row">{(profile?.target_job_titles || []).map((t: string) => <span className="chip" key={t}>{t}</span>)}</div>
              </div>
            ) : (
              <>
                <p className="muted small">You have not set target industries or job titles yet. Add them to your profile so recommendations stay aligned.</p>
                <Link to="/profile" className="mt-2" style={{ display: "inline-block" }}><Button size="sm" variant="primary">Set targets</Button></Link>
              </>
            )}
            {profile?.target_job_titles?.length > 0 && roles.length > 0 && (
              <div className="mt-2">
                <div className="tiny faint mb-1" style={{ fontWeight: 700, textTransform: "uppercase", letterSpacing: ".08em" }}>Quick pick from your targets</div>
                <div className="row" style={{ gap: 6 }}>
                  {(profile.target_job_titles as string[]).filter((t) => roles.includes(t)).map((t) => (
                    <button key={t} className="chip" onClick={() => { setRole(t); runAnalysis(industryId, t); }}>{t}</button>
                  ))}
                  {(profile.target_job_titles as string[]).filter((t) => roles.includes(t)).length === 0 && <span className="tiny faint">None of your target titles are role profiles in {industries.find((i: any) => i.id === industryId)?.name}. Pick the closest role above.</span>}
                </div>
              </div>
            )}
          </Card>

          <Card>
            <CardHead title="Recent analyses" sub="Saved gap reports" icon={<Clock size={17} color={PALETTE.textSecondary} />} />
            {reportsRes.loading && !reportsRes.data ? <Loading compact /> : (reportsRes.data?.reports || []).length === 0 ? (
              <div className="muted small">No saved analyses yet. Run your first one.</div>
            ) : (
              <div className="stack-sm">
                {(reportsRes.data?.reports || []).map((r: any) => (
                  <button key={r.id} onClick={() => loadReport(r.id)} className="list-row" style={{ border: `1px solid ${report?.id === r.id ? PALETTE.indigo300 : "var(--border)"}`, background: report?.id === r.id ? PALETTE.indigo50 : PALETTE.surface, borderRadius: 12, textAlign: "left", width: "100%" }}>
                    <ScoreRing score={r.readiness_score} size={42} stroke={4} />
                    <div className="grow">
                      <div className="strong small">{r.target?.label || r.industry_id}</div>
                      <div className="tiny faint">{timeAgo(r.created_at)} · {r.readiness_score}% ready</div>
                    </div>
                    <ArrowRight size={14} color={PALETTE.textSecondary} />
                  </button>
                ))}
              </div>
            )}
          </Card>

          <Card>
            <CardHead title="How readiness is calculated" icon={<Info size={17} color={PALETTE.indigo600} />} />
            <div className="stack-sm small muted">
              <div>• <strong>Have</strong> — the skill is in your profile, active resume or verified evidence bank (inferred resume skills count as partial until confirmed).</div>
              <div>• <strong>Transferable</strong> — you have a closely related skill from the same family or an established practice link; it earns partial credit and shows the bridge.</div>
              <div>• <strong>Not yet evidenced</strong> — nothing in your recorded evidence supports it yet. That is a gap to close, not a verdict on your ability.</div>
              <div className="mt-1">Essential skills carry 75% of the score and preferred skills 25%. Update your evidence and re-run to see the score move.</div>
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
