import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  Boxes,
  BrainCircuit,
  Building2,
  Car,
  CheckCircle2,
  CircleAlert,
  Code2,
  DollarSign,
  Factory,
  Gauge,
  GraduationCap,
  HeartPulse,
  Info,
  Landmark,
  Layers,
  Lightbulb,
  ListChecks,
  Map as MapIcon,
  Megaphone,
  RefreshCw,
  Rocket,
  ShieldCheck,
  Sparkles,
  Star,
  Target,
  TrendingUp,
  Wand2,
} from "lucide-react";
import { api, errorMessage } from "../api";
import { Badge, Button, Callout, Card, CardHead, EmptyState, ErrorBanner, Loading, ProgressBar, ScoreRing, useAsync, useToast } from "../ui";
import { sourceLabel } from "../format";
import { PALETTE } from "../theme";

const INDUSTRY_ICONS: Record<string, { icon: React.ReactNode; tone: string }> = {
  automotive: { icon: <Car />, tone: "tone-indigo" },
  software_it: { icon: <Code2 />, tone: "tone-teal" },
  artificial_intelligence: { icon: <BrainCircuit />, tone: "tone-violet" },
  healthcare: { icon: <HeartPulse />, tone: "tone-rose" },
  finance: { icon: <Landmark />, tone: "tone-green" },
  manufacturing: { icon: <Factory />, tone: "tone-amber" },
  aerospace: { icon: <Rocket />, tone: "tone-indigo" },
  cybersecurity: { icon: <ShieldCheck />, tone: "tone-slate" },
  data_science: { icon: <BarChart3 />, tone: "tone-teal" },
  product_management: { icon: <Boxes />, tone: "tone-violet" },
  marketing_digital: { icon: <Megaphone />, tone: "tone-amber" },
  education: { icon: <GraduationCap />, tone: "tone-green" },
};

function industryIcon(id: string) {
  return INDUSTRY_ICONS[id] || { icon: <Building2 />, tone: "tone-indigo" };
}

export default function IndustryIntelligence() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const listRes = useAsync(() => api.get("/industries"), []);
  const profileRes = useAsync(() => api.get("/profile"), []);
  const [selectedId, setSelectedId] = useState<string>(params.get("industry") || "");
  const [role, setRole] = useState<string>(params.get("role") || "");
  const [detail, setDetail] = useState<any | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [insight, setInsight] = useState<any | null>(null);
  const [insightLoading, setInsightLoading] = useState(false);
  const [savingTarget, setSavingTarget] = useState(false);

  const industries = listRes.data?.industries || [];
  const sourceInfo = listRes.data?.source_info;

  useEffect(() => {
    if (!selectedId && industries.length) {
      const targets = profileRes.data?.profile?.target_industries || [];
      const first = industries.find((i: any) => targets.includes(i.id)) || industries.find((i: any) => i.id === "automotive") || industries[0];
      setSelectedId(first.id);
    }
  }, [industries, profileRes.data, selectedId]);

  useEffect(() => {
    if (!selectedId) return;
    let cancelled = false;
    setDetailLoading(true);
    setDetailError(null);
    setInsight(null);
    api
      .get(`/industries/${selectedId}`)
      .then((res) => {
        if (cancelled) return;
        setDetail(res);
        const availableRoles = (res.roles || []).map((r: any) => r.title);
        if (role && !availableRoles.includes(role)) setRole("");
      })
      .catch((err) => !cancelled && setDetailError(errorMessage(err)))
      .finally(() => !cancelled && setDetailLoading(false));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  const selectIndustry = (id: string) => {
    setSelectedId(id);
    setRole("");
    setParams({ industry: id });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const changeRole = (value: string) => {
    setRole(value);
    const next: Record<string, string> = { industry: selectedId };
    if (value) next.role = value;
    setParams(next);
  };

  const generateInsight = async () => {
    if (!selectedId) return;
    setInsightLoading(true);
    setInsight(null);
    try {
      const res = await api.post(`/industries/${selectedId}/insight`, role ? { role } : {});
      setInsight(res);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setInsightLoading(false);
    }
  };

  const toggleTarget = async () => {
    if (!profileRes.data) return;
    setSavingTarget(true);
    try {
      const profile = { ...profileRes.data.profile };
      const targets: string[] = profile.target_industries || [];
      profile.target_industries = targets.includes(selectedId) ? targets.filter((t) => t !== selectedId) : [...targets, selectedId];
      await api.put("/profile", profile);
      toast(profile.target_industries.includes(selectedId) ? `${detail?.name} added to your target industries.` : `${detail?.name} removed from your target industries.`, "success");
      profileRes.reload();
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setSavingTarget(false);
    }
  };

  // NOTE: all hooks must run before any early return (rules of hooks)
  const personalization = detail?.personalization;
  const skillStats = useMemo(() => {
    if (!personalization) return { have: new Set<string>(), transfer: new Set<string>() };
    return { have: new Set<string>(personalization.have.map((h: any) => h.skill)), transfer: new Set<string>(personalization.transferable.map((t: any) => t.skill)) };
  }, [personalization]);

  if (listRes.loading && !listRes.data) return <Loading label="Loading the industry catalog…" />;
  if (listRes.error && !listRes.data) return <ErrorBanner message={listRes.error} onRetry={listRes.reload} />;

  const isTarget = !!profileRes.data?.profile?.target_industries?.includes(selectedId);
  const persp = personalization;
  const roles: any[] = detail?.roles || [];
  const gapHref = `/gaps?industry=${encodeURIComponent(selectedId)}${role ? `&role=${encodeURIComponent(role)}` : ""}`;
  const plannerHref = `/planner?industry=${encodeURIComponent(selectedId)}${role ? `&role=${encodeURIComponent(role)}` : ""}`;
  const studioHref = `/studio?target=industry&industry=${encodeURIComponent(selectedId)}${role ? `&role=${encodeURIComponent(role)}` : ""}`;
  const readyCount = persp ? persp.have?.length || 0 : 0;
  const ic = industryIcon(selectedId);

  return (
    <div className="stack-lg">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="page-eyebrow"><Building2 size={13} /> Industry Intelligence</div>
          <h1 className="page-title">Explore industries on your own terms</h1>
          <p className="page-sub">Twelve industries, their job families, skills, tools, certifications and career paths — with your current evidence overlaid so you can see where you already fit and what to build next.</p>
        </div>
        <div className="page-actions">
          <span className="pill"><BookOpen size={14} /> {industries.length} industries in catalog</span>
        </div>
      </div>

      <Callout kind="neutral">
        <strong>How to read this page:</strong> the catalog below is <strong>{sourceInfo?.label || "curated reference data"}</strong> — {sourceInfo?.basis || "general career guidance compiled from public occupational frameworks."} Generated insight cards are labelled separately as AI-generated or built-in deterministic recommendations.
      </Callout>

      {/* Industry selector */}
      <div className="grid grid-4" style={{ gap: 14 }}>
        {industries.map((ind: any) => {
          const icon = industryIcon(ind.id);
          const active = ind.id === selectedId;
          const pctReady = ind.preview.required_total ? Math.round((ind.preview.required_have / ind.preview.required_total) * 100) : 0;
          return (
            <button key={ind.id} className={`industry-card ${active ? "active" : ""}`} onClick={() => selectIndustry(ind.id)} style={{ textAlign: "left" }}>
              <div className="between" style={{ alignItems: "flex-start" }}>
                <div className={`industry-icon ${icon.tone}`}>{icon.icon}</div>
                <div className="row" style={{ gap: 5 }}>
                  {ind.preview.is_target && <Badge tone="indigo"><Star size={11} /> Target</Badge>}
                  {active && <Badge tone="teal">Viewing</Badge>}
                </div>
              </div>
              <div>
                <div className="strong" style={{ fontFamily: "var(--font-display)", fontSize: 15.4 }}>{ind.name}</div>
                <div className="muted small mt-1 clamp-2">{ind.blurb}</div>
              </div>
              <div style={{ marginTop: "auto", width: "100%" }}>
                <div className="between tiny muted" style={{ marginBottom: 4 }}><span>{ind.preview.required_have}/{ind.preview.required_total} core skills evidenced</span><span>{pctReady}%</span></div>
                <ProgressBar value={pctReady} size="thin" tone={pctReady >= 70 ? "green" : pctReady >= 40 ? "teal" : "amber"} />
                <div className="tiny faint mt-1">{ind.job_title_count} job titles · {ind.role_count} role profiles</div>
              </div>
            </button>
          );
        })}
      </div>

      {detailError && <ErrorBanner message={detailError} onRetry={() => setSelectedId(selectedId)} />}
      {detailLoading && !detail ? (
        <Card><Loading label="Loading industry profile…" /></Card>
      ) : detail ? (
        <div className="grid grid-2-1" style={{ alignItems: "start" }}>
          {/* Detail main */}
          <div className="stack-lg">
            <Card>
              <div className="row-top" style={{ gap: 14 }}>
                <div className={`industry-icon ${ic.tone}`} style={{ width: 52, height: 52, borderRadius: 16 }}>{ic.icon}</div>
                <div className="grow">
                  <div className="row" style={{ gap: 8 }}>
                    <h2 style={{ fontSize: 23 }}>{detail.name}</h2>
                    <Badge tone="indigo">{sourceLabel(detail.source_info?.type)}</Badge>
                    <Badge tone="neutral">v{detail.source_info?.version} · reviewed {detail.source_info?.reviewed}</Badge>
                  </div>
                  <p className="muted mt-1" style={{ fontSize: 14 }}>{detail.summary}</p>
                </div>
              </div>
              <div className="row mt-3">
                {detail.adjacent_industries_detail?.map((a: any) => (
                  <button key={a.id} className="chip" onClick={() => selectIndustry(a.id)} title="Related industry — skills often transfer"><TrendingUp size={13} /> {a.name}</button>
                ))}
              </div>
            </Card>

            <Card>
              <CardHead title="Job families & job titles" sub="Common ways work is organised in this industry." icon={<Layers size={17} color={PALETTE.indigo600} />} />
              <div className="stack-sm">
                <div>
                  <div className="tiny faint mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Job families</div>
                  <div className="row">{detail.job_families.map((f: string) => <span className="chip" key={f}>{f}</span>)}</div>
                </div>
                <div>
                  <div className="tiny faint mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Common job titles</div>
                  <div className="row">
                    {detail.job_titles.map((t: string) => {
                      const clickable = roles.some((r) => r.title === t);
                      return clickable ? (
                        <button key={t} className="chip" style={role === t ? { background: PALETTE.indigo50, borderColor: PALETTE.indigo300, color: PALETTE.indigo700 } : undefined} onClick={() => changeRole(role === t ? "" : t)} title="Select this role profile">{t}</button>
                      ) : (
                        <span className="chip" key={t}>{t}</span>
                      );
                    })}
                  </div>
                  <div className="tiny faint mt-1">Highlighted titles have a detailed role profile below.</div>
                </div>
              </div>
            </Card>

            <div className="grid grid-2">
              <Card>
                <CardHead title="Required & preferred skills" sub="Canonical skills used for matching and gap analysis." icon={<ListChecks size={17} color={PALETTE.teal} />} />
                <div className="tiny faint mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Core / required</div>
                <div className="row" style={{ gap: 6 }}>
                  {detail.required_skills.map((s: string) => (
                    <span className="chip" key={s} style={skillStats.have.has(s) ? { background: PALETTE.successSoft, borderColor: PALETTE.successBorder, color: PALETTE.successDark } : { background: PALETTE.warningSoft, borderColor: PALETTE.warningBorder, color: PALETTE.warningDark }} title={skillStats.have.has(s) ? "Evidenced in your profile, resume or evidence bank" : "Not yet evidenced in your profile"}>
                      {skillStats.have.has(s) ? <CheckCircle2 size={12} /> : <CircleAlert size={12} />} {s}
                    </span>
                  ))}
                </div>
                <div className="tiny faint mt-2 mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Preferred / advantage</div>
                <div className="row" style={{ gap: 6 }}>
                  {detail.preferred_skills.map((s: string) => (
                    <span className="chip" key={s} style={skillStats.have.has(s) ? { background: PALETTE.tealSoft, borderColor: PALETTE.tealBorder, color: PALETTE.tealDark } : skillStats.transfer.has(s) ? { background: PALETTE.violetSoft, borderColor: PALETTE.violetBorder, color: PALETTE.violetDark } : undefined}>{s}</span>
                  ))}
                </div>
                <div className="callout callout-neutral mt-2 tiny">Green = you already evidence it · amber = not yet evidenced · violet = transferable foundation. Run the full gap analysis for detail.</div>
              </Card>

              <Card>
                <CardHead title="Tools & technologies" sub="Frequently seen in this industry." icon={<Wand2 size={17} color={PALETTE.indigo500} />} />
                <div className="row" style={{ gap: 6 }}>
                  {detail.tools.map((t: string) => <span className="chip" key={t}>{t}</span>)}
                </div>
                <hr className="hr-soft" />
                <div className="tiny faint mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Emerging technologies & trends</div>
                <div className="bullet-list">
                  {detail.emerging_technologies.map((t: string) => (
                    <div className="bullet-item" key={t}><span className="bullet-dot" style={{ background: PALETTE.indigo300 }} /><span>{t}</span></div>
                  ))}
                </div>
              </Card>
            </div>

            <Card>
              <CardHead title="Certifications worth considering" sub="Curated suggestions — verify fees, eligibility and current relevance with the issuing body." icon={<GraduationCap size={17} color={PALETTE.warning} />} />
              <div className="grid grid-2" style={{ gap: 12 }}>
                {detail.certifications.map((c: any) => (
                  <div className="evidence-box" key={c.name} style={{ background: PALETTE.surface }}>
                    <div className="between" style={{ alignItems: "flex-start" }}>
                      <div className="strong small">{c.name}</div>
                      <Badge tone="neutral">{c.level}</Badge>
                    </div>
                    <div className="tiny muted mt-1">{c.issuer}</div>
                    <div className="small mt-1">{c.why}</div>
                  </div>
                ))}
              </div>
            </Card>

            <div className="grid grid-2">
              <Card>
                <CardHead title="Experience expectations" sub="What employers typically look for." icon={<Gauge size={17} color={PALETTE.teal} />} />
                <p className="small">{detail.experience_expectations.summary}</p>
                <div className="grid grid-2 mt-2" style={{ gap: 8 }}>
                  {Object.entries(detail.experience_expectations.typical_years).map(([level, years]) => (
                    <div className="evidence-box" key={level} style={{ padding: "8px 10px" }}>
                      <div className="tiny faint" style={{ textTransform: "capitalize", fontWeight: 700 }}>{level}</div>
                      <div className="strong small">{String(years)}</div>
                    </div>
                  ))}
                </div>
                <div className="bullet-list mt-2">
                  {detail.experience_expectations.notes.map((n: string) => <div className="bullet-item" key={n}><span className="bullet-dot" /><span className="small">{n}</span></div>)}
                </div>
              </Card>

              <Card>
                <CardHead title="Career progression paths" sub="Typical moves — timelines vary." icon={<TrendingUp size={17} color={PALETTE.indigo600} />} />
                <div className="stack-sm">
                  {detail.career_paths.map((p: any, i: number) => (
                    <div key={i} className="evidence-box" style={{ background: PALETTE.surface }}>
                      <div className="row small" style={{ gap: 6 }}><span className="strong">{p.from}</span><ArrowRight size={13} /><span className="strong" style={{ color: PALETTE.indigo700 }}>{p.to}</span></div>
                      <div className="tiny muted mt-1">{p.typical_years} · {p.notes}</div>
                    </div>
                  ))}
                </div>
              </Card>
            </div>

            <Card>
              <CardHead title="Role profiles in this industry" sub="Select a role to focus your gap analysis, roadmap, insight and tailoring." icon={<Target size={17} color={PALETTE.indigo600} />} />
              <div className="grid grid-2" style={{ gap: 12 }}>
                {roles.map((r: any) => {
                  const active = role === r.title;
                  return (
                    <button key={r.title} className="evidence-box" onClick={() => changeRole(active ? "" : r.title)} style={{ textAlign: "left", cursor: "pointer", background: active ? PALETTE.indigo50 : PALETTE.surface, borderColor: active ? PALETTE.indigo300 : "var(--border)" }}>
                      <div className="between" style={{ alignItems: "flex-start" }}>
                        <div className="strong" style={{ color: PALETTE.text }}>{r.title}</div>
                        <Badge tone={active ? "indigo" : "neutral"}>{r.level}</Badge>
                      </div>
                      <div className="small muted mt-1">{r.description}</div>
                      <div className="row mt-2" style={{ gap: 5 }}>
                        {r.required_skills.slice(0, 4).map((s: string) => <span key={s} className="tiny" style={{ background: PALETTE.surfaceMuted, padding: "2px 7px", borderRadius: 6 }}>{s}</span>)}
                        {r.required_skills.length > 4 && <span className="tiny faint">+{r.required_skills.length - 4} more</span>}
                      </div>
                    </button>
                  );
                })}
              </div>
            </Card>
          </div>

          {/* Right rail */}
          <div className="stack-lg" style={{ position: "sticky", top: 84 }}>
            <Card>
              <CardHead title="Your fit" sub={role ? `Role focus: ${role}` : "General industry view — pick a role above for precision."} icon={<Target size={17} color={PALETTE.indigo600} />} />
              {persp ? (
                <>
                  <div className="row" style={{ gap: 14, alignItems: "center" }}>
                    <ScoreRing score={persp.readiness_score} size={92} label="Ready" />
                    <div className="grow">
                      <div className="strong" style={{ fontSize: 14.4 }}>{persp.readiness_level === "strong" ? "Strong readiness" : persp.readiness_level === "good" ? "Good readiness" : persp.readiness_level === "building" ? "Building readiness" : "Early stage"}</div>
                      <div className="muted small mt-1">{persp.readiness_summary}</div>
                    </div>
                  </div>
                  <div className="row mt-3" style={{ gap: 6 }}>
                    <Button size="sm" variant={isTarget ? "success" : "secondary"} onClick={toggleTarget} loading={savingTarget}><Star /> {isTarget ? "Target industry" : "Set as target"}</Button>
                    <Badge tone="neutral">{readyCount} matched skill{readyCount === 1 ? "" : "s"}</Badge>
                  </div>
                  <hr className="hr-soft" />
                  <div className="stack-sm">
                    {persp.have?.length > 0 && (
                      <div>
                        <div className="tiny faint mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Already evidenced</div>
                        <div className="row" style={{ gap: 5 }}>{persp.have.slice(0, 8).map((h: any) => <Badge key={h.skill} tone={h.strength === "strong" ? "green" : "teal"}>{h.skill}</Badge>)}</div>
                      </div>
                    )}
                    {persp.transferable?.length > 0 && (
                      <div>
                        <div className="tiny faint mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Transferable foundation</div>
                        <div className="stack-sm" style={{ gap: 5 }}>
                          {persp.transferable.slice(0, 4).map((t: any) => (
                            <div key={t.skill} className="small"><span className="chip" style={{ padding: "2px 8px", fontSize: 12 }}>{t.from_skill}</span> <ArrowRight size={12} style={{ verticalAlign: "middle", color: PALETTE.indigo400 }} /> <span className="strong">{t.skill}</span></div>
                          ))}
                        </div>
                      </div>
                    )}
                    {persp.missing_essential?.length > 0 && (
                      <div>
                        <div className="tiny faint mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Essential gaps for the industry</div>
                        <div className="row" style={{ gap: 5 }}>{persp.missing_essential.map((s: string) => <Badge key={s} tone="amber">{s}</Badge>)}</div>
                      </div>
                    )}
                    {persp.missing_essential?.length === 0 && <div className="callout callout-success tiny"><CheckCircle2 size={14} /><div>No essential industry-level gaps found in your recorded evidence.</div></div>}
                  </div>
                </>
              ) : (
                <Loading compact label="Assessing your fit…" />
              )}
              <hr className="hr-soft" />
              <div className="stack-sm">
                <Link to={gapHref}><Button variant="primary" block><ListChecks /> Full skills gap analysis {role ? `for ${role}` : ""} <ArrowRight /></Button></Link>
                <div className="row" style={{ gap: 8 }}>
                  <Link to={plannerHref} style={{ flex: 1 }}><Button block><MapIcon /> Build transition plan</Button></Link>
                  <Link to={studioHref} style={{ flex: 1 }}><Button block><Sparkles /> Tailor resume</Button></Link>
                </div>
              </div>
            </Card>

            <Card>
              <CardHead title="Insight for you" sub="Grounded in your evidence + the curated catalog" icon={<Lightbulb size={17} color={PALETTE.warning} />} />
              {!insight && !insightLoading && (
                <>
                  <p className="muted small">Generate a practical positioning summary and recommendations for {role ? `${role} in ${detail.name}` : detail.name}. With the built-in engine this is deterministic and free; with a configured AI provider it is clearly labelled as AI-generated.</p>
                  <Button className="mt-2" variant="primary" onClick={generateInsight}><Sparkles /> Generate insight</Button>
                </>
              )}
              {insightLoading && <Loading label="Generating insight…" />}
              {insight && (
                <div className="stack-sm">
                  <div className="row" style={{ gap: 6 }}>
                    <Badge tone={insight.source_type === "ai_generated" ? "violet" : "teal"}>{insight.source_type === "ai_generated" ? <Sparkles size={11} /> : <ShieldCheck size={11} />} {insight.source_label}</Badge>
                    <span className="tiny faint">via {insight.generated_by}</span>
                  </div>
                  <p className="small" style={{ fontSize: 13.6 }}>{insight.summary}</p>
                  <div className="stack-sm">
                    {insight.recommendations?.map((r: any, i: number) => (
                      <div className="evidence-box" key={i}>
                        <div className="strong small">{r.title}</div>
                        <div className="small muted mt-1">{r.why}</div>
                      </div>
                    ))}
                  </div>
                  {insight.note && <Callout kind="warn"><span className="small">{insight.note}</span></Callout>}
                  <div className="tiny faint">{insight.disclaimer}</div>
                  <Button size="sm" onClick={generateInsight}><RefreshCw /> Regenerate</Button>
                </div>
              )}
            </Card>

            <Card>
              <div className="row-top" style={{ gap: 9 }}>
                <Info size={16} color={PALETTE.indigo600} style={{ marginTop: 2, flex: "none" }} />
                <div className="tiny muted">
                  <strong>Source separation.</strong> Catalog data is curated reference material ({detail.source_info?.label}). Insight cards state whether they are deterministic or AI-generated. Neither is live-verified market data — always confirm requirements with employers.
                </div>
              </div>
            </Card>
          </div>
        </div>
      ) : null}
    </div>
  );
}
