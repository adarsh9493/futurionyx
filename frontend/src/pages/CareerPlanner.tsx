import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  BookOpen,
  BriefcaseBusiness,
  Check,
  Clock,
  ExternalLink,
  Flag,
  FolderGit2,
  GraduationCap,
  Info,
  Lightbulb,
  Map as MapIcon,
  RefreshCw,
  Sparkles,
  Target,
  Trash2,
  Users,
} from "lucide-react";
import { api, errorMessage } from "../api";
import { Badge, Button, Callout, Card, CardHead, EmptyState, ErrorBanner, Field, Loading, Modal, ProgressBar, ScoreRing, useAsync, useToast, type Tone } from "../ui";
import { formatDate, timeAgo } from "../format";
import { PALETTE } from "../theme";

const TYPE_META: Record<string, { label: string; tone: Tone; icon: React.ReactNode }> = {
  learn: { label: "Learn", tone: "indigo", icon: <BookOpen /> },
  project: { label: "Project", tone: "violet", icon: <FolderGit2 /> },
  certification: { label: "Certification", tone: "amber", icon: <GraduationCap /> },
  networking: { label: "Networking", tone: "teal", icon: <Users /> },
  portfolio: { label: "Portfolio", tone: "teal", icon: <BriefcaseBusiness /> },
  application: { label: "Apply", tone: "green", icon: <Target /> },
  interview: { label: "Interview", tone: "green", icon: <Flag /> },
};

export default function CareerPlanner() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const listRes = useAsync(() => api.get("/career/roadmaps"), []);
  const industriesRes = useAsync(() => api.get("/industries"), []);
  const profileRes = useAsync(() => api.get("/profile"), []);
  const [roadmap, setRoadmap] = useState<any | null>(null);
  const [loadingRoadmap, setLoadingRoadmap] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [industryId, setIndustryId] = useState(params.get("industry") || "");
  const [role, setRole] = useState(params.get("role") || "");
  const [roles, setRoles] = useState<string[]>([]);
  const [generating, setGenerating] = useState(false);
  const [toggling, setToggling] = useState<string | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const roadmaps = listRes.data?.roadmaps || [];
  const industries = industriesRes.data?.industries || [];
  const profile = profileRes.data?.profile;

  const loadRoadmap = useCallback(async (id: string) => {
    setLoadingRoadmap(true);
    setError(null);
    try {
      const rm = await api.get(`/career/roadmaps/${id}`);
      setRoadmap(rm);
    } catch (err) {
      setError(errorMessage(err));
      setRoadmap(null);
    } finally {
      setLoadingRoadmap(false);
    }
  }, []);

  // initial selection: URL roadmap → list
  useEffect(() => {
    const id = params.get("roadmap");
    if (id) {
      if (roadmap?.id !== id) loadRoadmap(id);
    } else if (!roadmap && roadmaps.length) {
      loadRoadmap(roadmaps[0].id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listRes.data]);

  // default industry for the generator form
  useEffect(() => {
    if (industryId || !industries.length) return;
    const targets = profile?.target_industries || [];
    setIndustryId(industries.find((i: any) => targets.includes(i.id))?.id || industries[0].id);
  }, [industries, profile, industryId]);

  useEffect(() => {
    if (!industryId) return;
    let cancelled = false;
    api.get(`/industries/${industryId}`).then((d) => {
      if (cancelled) return;
      const list = (d.roles || []).map((r: any) => r.title);
      setRoles(list);
      if (role && !list.includes(role)) setRole("");
    }).catch(() => !cancelled && setRoles([]));
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [industryId]);

  const generate = async () => {
    if (!industryId) return;
    setGenerating(true);
    setError(null);
    try {
      const rm = await api.post("/career/roadmaps", { industry_id: industryId, role: role || null });
      setRoadmap(rm);
      setParams({ roadmap: rm.id });
      listRes.reload();
      toast("30/60/90-day plan generated from a fresh gap analysis.", "success");
    } catch (err) {
      setError(errorMessage(err));
      toast(errorMessage(err), "error");
    } finally {
      setGenerating(false);
    }
  };

  const openRoadmap = (id: string) => {
    setParams({ roadmap: id });
    loadRoadmap(id);
  };

  const toggleItem = async (item: any) => {
    if (!roadmap) return;
    setToggling(item.id);
    try {
      const updated = await api.patch(`/career/roadmaps/${roadmap.id}/items/${item.id}`, { done: !item.done });
      setRoadmap(updated);
      listRes.reload();
      if (!item.done) toast(`Completed: ${item.title}`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setToggling(null);
    }
  };

  const deleteRoadmap = async () => {
    if (!roadmap) return;
    setDeleting(true);
    try {
      await api.del(`/career/roadmaps/${roadmap.id}`);
      toast("Roadmap deleted.", "success");
      setDeleteOpen(false);
      setRoadmap(null);
      setParams({});
      const res = await api.get("/career/roadmaps");
      listRes.reload();
      if (res.roadmaps?.length) {
        setParams({ roadmap: res.roadmaps[0].id });
        await loadRoadmap(res.roadmaps[0].id);
      }
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setDeleting(false);
    }
  };

  const studioHref = roadmap ? `/studio?target=industry&industry=${encodeURIComponent(roadmap.target.industry_id)}${roadmap.target.role ? `&role=${encodeURIComponent(roadmap.target.role)}` : ""}` : "/studio";
  const totalHours = roadmap ? roadmap.phases.flatMap((p: any) => p.items).reduce((sum: number, it: any) => sum + (it.effort_hours || 0), 0) : 0;

  return (
    <div className="stack-lg">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="page-eyebrow"><MapIcon size={13} /> Career Transition Planner</div>
          <h1 className="page-title">A realistic 30 / 60 / 90-day roadmap to your next move</h1>
          <p className="page-sub">Built from a fresh gap analysis: essentials first, optional advantages second, and your existing transferable strengths woven in. Tick items off as you go — progress is saved automatically.</p>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => roadmap && loadRoadmap(roadmap.id)} />}

      <Card>
        <CardHead title="Create a new transition plan" sub="Pick any target — pivoting to a new industry is exactly what this planner is for." icon={<Sparkles size={17} color={PALETTE.indigo600} />} />
        <div className="form-grid target-form">
          <Field label="Target industry">
            <select className="select" value={industryId} onChange={(e) => { setIndustryId(e.target.value); setRole(""); }}>
              {industries.map((i: any) => <option key={i.id} value={i.id}>{i.name}</option>)}
            </select>
          </Field>
          <Field label="Target role" hint="Optional — general industry plans are broader.">
            <select className="select" value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="">General industry (no specific role)</option>
              {roles.map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
          </Field>
          <Button variant="primary" size="lg" onClick={generate} loading={generating} disabled={!industryId}><MapIcon /> Generate 30/60/90-day plan</Button>
        </div>
      </Card>

      <div className="grid grid-2-1" style={{ alignItems: "start" }}>
        <div className="stack-lg" style={{ minWidth: 0 }}>
          {loadingRoadmap && !roadmap ? (
            <Card><Loading label="Loading roadmap…" /></Card>
          ) : !roadmap ? (
            <Card>
              <EmptyState
                icon={<MapIcon />}
                title="No transition plan yet"
                description="Choose a target above to generate your first 90-day plan. Each plan includes learning actions, portfolio projects, certification guidance, networking and application milestones — with the reason behind every step."
              />
            </Card>
          ) : (
            <>
              <Card>
                <div className="between" style={{ alignItems: "flex-start" }}>
                  <div className="grow" style={{ minWidth: 230 }}>
                    <div className="page-eyebrow" style={{ marginBottom: 4 }}><Target size={13} /> {roadmap.target.label}</div>
                    <h2 style={{ fontSize: 22 }}>{roadmap.title}</h2>
                    <p className="muted mt-1">{roadmap.summary}</p>
                    <div className="row mt-2" style={{ gap: 7 }}>
                      <Badge tone={roadmap.progress.done === roadmap.progress.total ? "green" : "indigo"}>{roadmap.progress.done} / {roadmap.progress.total} actions complete</Badge>
                      <Badge tone="neutral"><Clock size={12} /> ~{Math.round(totalHours)} planned hours</Badge>
                      <Badge tone="neutral">Readiness at creation: {roadmap.readiness_score}%</Badge>
                      <Badge tone="neutral">Created {formatDate(roadmap.created_at)}</Badge>
                    </div>
                  </div>
                  <div className="row" style={{ gap: 6 }}>
                    <Button size="sm" onClick={() => loadRoadmap(roadmap.id)}><RefreshCw /> Refresh</Button>
                    <Button size="sm" variant="ghost" onClick={() => setDeleteOpen(true)} title="Delete roadmap"><Trash2 /></Button>
                  </div>
                </div>
                <div className="row mt-3" style={{ gap: 20, alignItems: "center" }}>
                  <ScoreRing score={roadmap.progress.percent} size={96} stroke={9} label="Done" tone={roadmap.progress.percent >= 67 ? "green" : roadmap.progress.percent >= 34 ? "teal" : "indigo"} />
                  <div className="grow stack-sm">
                    {roadmap.phases.map((ph: any) => (
                      <div key={ph.phase}>
                        <div className="between small" style={{ marginBottom: 4 }}>
                          <span><strong>{ph.phase}. {ph.title}</strong> <span className="muted">· {ph.days}</span></span>
                          <span className="muted">{roadmap.progress.phases.find((x: any) => x.phase === ph.phase)?.done ?? 0}/{ph.items.length}</span>
                        </div>
                        <ProgressBar value={roadmap.progress.phases.find((x: any) => x.phase === ph.phase)?.percent ?? 0} tone={ph.phase === 1 ? "indigo" : ph.phase === 2 ? "teal" : "green"} size="thin" />
                      </div>
                    ))}
                  </div>
                </div>
                <div className="row mt-3">
                  <Link to={studioHref}><Button variant="primary"><Sparkles /> Tailor my resume for this target</Button></Link>
                  <Link to={`/gaps?industry=${encodeURIComponent(roadmap.target.industry_id)}${roadmap.target.role ? `&role=${encodeURIComponent(roadmap.target.role)}` : ""}`}><Button>Re-check my gap analysis</Button></Link>
                  <Link to="/discovery"><Button variant="ghost">Add supporting evidence</Button></Link>
                </div>
              </Card>

              <div className="grid grid-3" style={{ gap: 16, alignItems: "start" }}>
                {roadmap.phases.map((ph: any) => {
                  const prog = roadmap.progress.phases.find((x: any) => x.phase === ph.phase);
                  const accent = ph.phase === 1 ? "indigo" : ph.phase === 2 ? "teal" : "green";
                  return (
                    <Card key={ph.phase} style={{ padding: 16, borderTop: `4px solid ${ph.phase === 1 ? PALETTE.indigo500 : ph.phase === 2 ? PALETTE.teal : PALETTE.success}` }}>
                      <div className="row mb-1" style={{ gap: 7 }}>
                        <Badge tone={accent as Tone}>Phase {ph.phase}</Badge>
                        <span className="tiny faint strong">{ph.days}</span>
                      </div>
                      <h3 style={{ fontSize: 17 }}>{ph.title}</h3>
                      <p className="muted small mt-1" style={{ minHeight: 44 }}>{ph.focus}</p>
                      <div className="mt-2">
                        <div className="between tiny muted" style={{ marginBottom: 4 }}><span>{prog?.done ?? 0} of {ph.items.length} done</span><span>{prog?.percent ?? 0}%</span></div>
                        <ProgressBar value={prog?.percent ?? 0} tone={accent as any} size="thin" />
                      </div>
                      <div className="stack-sm mt-3">
                        {ph.items.map((it: any) => {
                          const meta = TYPE_META[it.type] || { label: it.type, tone: "neutral" as Tone, icon: <Lightbulb /> };
                          return (
                            <div key={it.id} className={`plan-item ${it.done ? "done" : ""}`}>
                              <button className={`plan-check ${it.done ? "checked" : ""}`} onClick={() => toggleItem(it)} disabled={toggling === it.id} aria-label={it.done ? `Mark "${it.title}" as not done` : `Mark "${it.title}" as done`} title={it.done ? "Mark as not done" : "Mark as done"}>
                                {it.done && <Check />}
                              </button>
                              <div className="grow" style={{ minWidth: 0 }}>
                                <div className="plan-title strong" style={{ fontSize: 13.3, lineHeight: 1.4 }}>{it.title}</div>
                                <div className="row mt-1" style={{ gap: 5 }}>
                                  <Badge tone={meta.tone}>{meta.icon}{meta.label}</Badge>
                                  <span className="tiny faint"><Clock size={11} style={{ verticalAlign: "-1px" }} /> ~{it.effort_hours}h</span>
                                  {it.skill && <span className="tiny faint">· {it.skill}</span>}
                                </div>
                                <div className="small muted mt-1" style={{ lineHeight: 1.5 }}>{it.description}</div>
                                <details style={{ marginTop: 4 }}>
                                  <summary className="tiny" style={{ cursor: "pointer", color: PALETTE.indigo600, fontWeight: 600 }}>Why this matters</summary>
                                  <div className="tiny muted mt-1">{it.why}</div>
                                </details>
                                {it.resource?.url && (
                                  <a href={it.resource.url} target="_blank" rel="noreferrer noopener" className="btn-link tiny" style={{ display: "inline-flex", alignItems: "center", gap: 4, marginTop: 5 }}>
                                    {it.resource.title} {it.resource.cost ? `· ${it.resource.cost}` : ""} <ExternalLink size={11} />
                                  </a>
                                )}
                                {it.resource && !it.resource.url && (it.type === "certification") && (
                                  <div className="tiny faint mt-1">{it.resource.title}{it.resource.provider ? ` · ${it.resource.provider}` : ""}{it.resource.cost ? ` · ${it.resource.cost}` : ""}</div>
                                )}
                                {it.done && it.completed_at && <div className="tiny" style={{ color: PALETTE.tealDark, marginTop: 5 }}>✓ Completed {formatDate(it.completed_at)}</div>}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                      <div className="evidence-box mt-3" style={{ padding: "8px 10px" }}>
                        <div className="ev-label"><Flag size={11} /> Milestone</div>
                        <div className="tiny">{ph.milestone}</div>
                      </div>
                    </Card>
                  );
                })}
              </div>

              <Card>
                <CardHead title="Important notes & limitations" icon={<Info size={17} color={PALETTE.indigo600} />} />
                <div className="bullet-list">
                  {roadmap.notes?.map((n: string, i: number) => <div className="bullet-item small" key={i}><span className="bullet-dot" /><span>{n}</span></div>)}
                </div>
                <div className="tiny faint mt-2">{roadmap.disclaimer} Source: {roadmap.source_info?.label} · reviewed {roadmap.source_info?.reviewed}.</div>
              </Card>
            </>
          )}
        </div>

        {/* Right rail */}
        <div className="stack-lg" style={{ position: "sticky", top: 84 }}>
          <Card>
            <CardHead title="Your roadmaps" sub={`${roadmaps.length} saved plan${roadmaps.length === 1 ? "" : "s"}`} actions={<Button size="sm" variant="ghost" onClick={() => listRes.reload()} title="Refresh list"><RefreshCw /></Button>} />
            {roadmaps.length === 0 ? (
              <div className="muted small">No plans yet. Generate one above.</div>
            ) : (
              <div className="stack-sm">
                {roadmaps.map((r: any) => (
                  <button key={r.id} onClick={() => openRoadmap(r.id)} className="list-row" style={{ border: `1px solid ${roadmap?.id === r.id ? PALETTE.indigo300 : "var(--border)"}`, background: roadmap?.id === r.id ? PALETTE.indigo50 : PALETTE.surface, borderRadius: 12, textAlign: "left", width: "100%", alignItems: "flex-start" }}>
                    <div className="grow">
                      <div className="strong small">{r.target?.label || r.title}</div>
                      <div className="tiny faint mt-1">{r.progress.done}/{r.progress.total} done · updated {timeAgo(r.updated_at)}</div>
                      <div className="mt-1"><ProgressBar value={r.progress.percent} size="thin" tone={r.progress.percent >= 67 ? "green" : "indigo"} /></div>
                    </div>
                    <span className="tiny strong" style={{ color: PALETTE.indigo700 }}>{r.progress.percent}%</span>
                  </button>
                ))}
              </div>
            )}
          </Card>

          <Card>
            <CardHead title="How to use your plan" icon={<Lightbulb size={17} color={PALETTE.warning} />} />
            <div className="stack-sm small muted">
              <div>• <strong>Essentials first.</strong> Phase 1 targets the most important missing required skills. Optional advantages wait until essentials are covered.</div>
              <div>• <strong>Projects beat certificates alone.</strong> Every plan includes at least one portfolio project so you have reviewable proof, not just course completions.</div>
              <div>• <strong>Tick items honestly.</strong> Checking an item tracks your plan progress only — it does not claim a new skill on your resume. Add real evidence to your bank when you have it.</div>
              <div>• <strong>Re-run the gap analysis</strong> after completing projects, certifications or new approved evidence; then regenerate the roadmap for a fresh plan.</div>
            </div>
          </Card>

          {roadmap?.target && (
            <Card>
              <CardHead title="Target snapshot" icon={<Target size={17} color={PALETTE.indigo600} />} />
              <dl className="kv small">
                <dt>Industry</dt><dd>{roadmap.target.industry_name}</dd>
                <dt>Role</dt><dd>{roadmap.target.role || "General industry"}</dd>
                <dt>Readiness</dt><dd>{roadmap.readiness_score}% · {roadmap.readiness_level}</dd>
                <dt>Gap report</dt><dd><Link className="btn-link" to={`/gaps?industry=${encodeURIComponent(roadmap.target.industry_id)}${roadmap.target.role ? `&role=${encodeURIComponent(roadmap.target.role)}` : ""}`}>Open analysis <ArrowRight size={12} style={{ verticalAlign: "-1px" }} /></Link></dd>
              </dl>
            </Card>
          )}
        </div>
      </div>

      <Modal
        open={deleteOpen}
        title="Delete this roadmap?"
        onClose={() => !deleting && setDeleteOpen(false)}
        footer={
          <>
            <Button onClick={() => setDeleteOpen(false)} disabled={deleting}>Cancel</Button>
            <Button variant="danger" onClick={deleteRoadmap} loading={deleting}><Trash2 /> Delete roadmap</Button>
          </>
        }
      >
        <p className="small">Delete <strong>{roadmap?.title}</strong> and its progress? The gap analysis it was built from is kept, and you can generate a new plan at any time.</p>
      </Modal>
    </div>
  );
}
