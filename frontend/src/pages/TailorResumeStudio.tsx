import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  BadgeCheck,
  BriefcaseBusiness,
  Building2,
  Check,
  CheckCircle2,
  Download,
  FileText,
  GitCompare,
  History,
  Info,
  Lightbulb,
  Pencil,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Target,
  Trash2,
  X,
  XCircle,
} from "lucide-react";
import { api, errorMessage } from "../api";
import { Badge, Button, Callout, Card, CardHead, DiffText, EmptyState, ErrorBanner, Field, Loading, Tabs, useAsync, useToast, type Tone } from "../ui";
import { formatDate, timeAgo } from "../format";
import { PALETTE } from "../theme";

const CHANGE_META: Record<string, { label: string; tone: Tone }> = {
  rewrite_summary: { label: "Summary rewrite", tone: "indigo" },
  rewrite_bullet: { label: "Bullet rewrite", tone: "violet" },
  add_skill: { label: "Add evidenced skill", tone: "teal" },
  remove_bullet: { label: "Remove duplicate bullet", tone: "amber" },
};
const STATUS_META: Record<string, { label: string; tone: Tone }> = {
  proposed: { label: "Awaiting review", tone: "amber" },
  accepted: { label: "Accepted", tone: "green" },
  rejected: { label: "Rejected", tone: "neutral" },
};

function GroundingBadge({ change }: { change: any }) {
  const g = change.grounding;
  if (!g) return null;
  if (g.passed) return <Badge tone="green" title="Every number in the proposed text also appears in your source content."><ShieldCheck size={11} /> Grounded</Badge>;
  return (
    <Badge tone="rose" title={`Numbers not found in your source content: ${(g.new_numbers || []).join(", ")}`}>
      <AlertTriangle size={11} /> Check numbers: {g.new_numbers?.length ? `+${g.new_numbers.join(", +")}` : "verify"}
    </Badge>
  );
}

function EngineBadge({ engine }: { engine: string }) {
  if (engine === "builtin") return <Badge tone="neutral"><ShieldCheck size={11} /> Built-in engine</Badge>;
  if (engine === "ai_assisted") return <Badge tone="violet"><Sparkles size={11} /> AI-assisted (grounded)</Badge>;
  if (engine.startsWith("openai-compatible:")) return <Badge tone="violet"><Sparkles size={11} /> {engine}</Badge>;
  if (engine.startsWith("ollama:")) return <Badge tone="teal"><Sparkles size={11} /> {engine}</Badge>;
  return <Badge tone="violet">{engine}</Badge>;
}

export default function TailorResumeStudio() {
  const { toast } = useToast();
  const [params, setParams] = useSearchParams();
  const resumesRes = useAsync(() => api.get("/resumes"), []);
  const setsRes = useAsync(() => api.get("/studio/change-sets"), []);
  const industriesRes = useAsync(() => api.get("/industries"), []);
  const jobsRes = useAsync(() => api.get("/jobs"), []);

  const [targetType, setTargetType] = useState<"role" | "industry" | "job">((params.get("target") as any) || "role");
  const [baseResumeId, setBaseResumeId] = useState("");
  const [baseVersionId, setBaseVersionId] = useState("");
  const [industryId, setIndustryId] = useState(params.get("industry") || "");
  const [industryRole, setIndustryRole] = useState(params.get("target") === "industry" ? params.get("role") || "" : "");
  const [roleTitle, setRoleTitle] = useState(params.get("target") !== "industry" ? params.get("role") || "" : "");
  const [roleIndustryId, setRoleIndustryId] = useState(params.get("industry") || "");
  const [jobId, setJobId] = useState(params.get("target") === "job" ? params.get("job") || "" : "");
  const [industryRoles, setIndustryRoles] = useState<string[]>([]);
  const [generating, setGenerating] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [setDetail, setSetDetail] = useState<any | null>(null);
  const [setLoading, setSetLoading] = useState(false);
  const [setError, setSetError] = useState<string | null>(null);
  const [appliedVersion, setAppliedVersion] = useState<any | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [busyChange, setBusyChange] = useState<string | null>(null);
  const [applying, setApplying] = useState(false);
  const [applyError, setApplyError] = useState<string | null>(null);
  const [exporting, setExporting] = useState<string | null>(null);

  const resumes = resumesRes.data?.resumes || [];
  // Job/role tailoring history only; career-targeted master-resume assessments have their own workflow.
  const changeSets = (setsRes.data?.change_sets || []).filter((s: any) => s.target_type !== "career_direction");
  const industries = industriesRes.data?.industries || [];
  const jobs = jobsRes.data?.jobs || [];
  const baseResume = resumes.find((r: any) => r.id === baseResumeId);
  const baseVersions = baseResume?.versions || [];

  /* ---------- initial selections from URL / data ---------- */
  useEffect(() => {
    if (!resumes.length) return;
    setBaseResumeId((cur) => cur || params.get("resume") || resumes.find((r: any) => r.is_master)?.id || resumes[0].id);
  }, [resumes, params]);

  useEffect(() => {
    if (!baseResume) return;
    setBaseVersionId((cur) => (cur && baseResume.versions?.some((v: any) => v.id === cur) ? cur : baseResume.active_version_id || baseResume.versions?.[0]?.id || ""));
  }, [baseResume]);

  useEffect(() => {
    if (!industryId && industries.length) {
      const preferred = params.get("industry") || industries[0].id;
      setIndustryId(preferred);
      if (!roleIndustryId) setRoleIndustryId(preferred);
    }
  }, [industries, industryId, roleIndustryId, params]);

  useEffect(() => {
    if (!industryId) return;
    let cancelled = false;
    api.get(`/industries/${industryId}`).then((d) => {
      if (cancelled) return;
      const list = (d.roles || []).map((r: any) => r.title);
      setIndustryRoles(list);
      if (industryRole && !list.includes(industryRole)) setIndustryRole("");
    }).catch(() => !cancelled && setIndustryRoles([]));
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [industryId]);

  const loadSet = useCallback(async (id: string) => {
    setSetLoading(true);
    setSetError(null);
    setEditingId(null);
    try {
      const res = await api.get(`/studio/change-sets/${id}`);
      setSetDetail(res);
      setAppliedVersion(null);
      setApplyError(null);
    } catch (err) {
      setSetError(errorMessage(err));
      setSetDetail(null);
    } finally {
      setSetLoading(false);
    }
  }, []);

  useEffect(() => {
    const id = params.get("set");
    if (id && setDetail?.id !== id) loadSet(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params]);

  // when no set param, pick most recent set
  useEffect(() => {
    if (params.get("set") || setDetail) return;
    if (changeSets.length) {
      loadSet(changeSets[0].id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [changeSets.length]);

  /* ---------- generate ---------- */
  const generate = async () => {
    setFormError(null);
    if (!baseResumeId || !baseVersionId) {
      setFormError("Choose the resume and version you want to tailor.");
      return;
    }
    const target: any = {};
    if (targetType === "role") {
      if (!roleTitle.trim()) {
        setFormError("Enter the target role title (for example 'Data Analyst' or 'Charge Nurse').");
        return;
      }
      target.role = roleTitle.trim();
      if (roleIndustryId) target.industry_id = roleIndustryId;
    } else if (targetType === "industry") {
      if (!industryId) {
        setFormError("Choose a target industry.");
        return;
      }
      target.industry_id = industryId;
      if (industryRole) target.role = industryRole;
    } else {
      if (!jobId) {
        setFormError("Choose a saved job. If you have not saved one yet, add it in Job Matching first.");
        return;
      }
      target.job_id = jobId;
    }
    setGenerating(true);
    try {
      const res = await api.post("/studio/change-sets", { resume_id: baseResumeId, version_id: baseVersionId, target_type: targetType, target });
      setSetDetail(res);
      setAppliedVersion(null);
      setSetError(null);
      setEditingId(null);
      setApplyError(null);
      setParams({ set: res.id });
      setsRes.reload();
      const n = res.changes?.length || 0;
      toast(n ? `${n} reviewable change${n === 1 ? "" : "s"} proposed — nothing has been applied yet.` : "No grounded changes were needed — your resume already looks aligned for this target.", n ? "success" : "info");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setFormError(errorMessage(err));
      toast(errorMessage(err), "error");
    } finally {
      setGenerating(false);
    }
  };

  const refreshSet = async (id: string) => {
    try {
      setSetDetail(await api.get(`/studio/change-sets/${id}`));
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  const review = async (change: any, action: "accept" | "reject" | "reset", proposedText?: string) => {
    if (!setDetail) return;
    setBusyChange(change.id);
    try {
      const payload: any = { action };
      if (proposedText !== undefined) payload.proposed_text = proposedText;
      const res = await api.patch(`/studio/changes/${change.id}`, payload);
      setSetDetail((prev: any) => prev ? { ...prev, changes: prev.changes.map((c: any) => (c.id === res.change.id ? res.change : c)), counts: res.counts } : prev);
      setEditingId(null);
      if (action === "accept") toast(proposedText !== undefined ? "Edited change accepted." : "Change accepted. Apply accepted changes to create a new resume version.", "success");
      else if (action === "reject") toast("Change rejected — it will not be applied.", "info");
      else toast("Reset to the original generated proposal.", "info");
      setsRes.reload();
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusyChange(null);
    }
  };

  const applyAccepted = async () => {
    if (!setDetail) return;
    setApplying(true);
    setApplyError(null);
    try {
      const res = await api.post(`/studio/change-sets/${setDetail.id}/apply`, {});
      setSetDetail(res.change_set);
      setAppliedVersion(res.version);
      toast(`New version v${res.version.version_number} created from accepted changes. Your original version is untouched.`, "success");
      resumesRes.reload();
      setsRes.reload();
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setApplyError(errorMessage(err));
      toast(errorMessage(err), "error");
    } finally {
      setApplying(false);
    }
  };

  const exportVersion = async (resumeId: string, versionId: string, format: "docx" | "pdf") => {
    setExporting(`${versionId}-${format}`);
    try {
      const filename = await api.download(`/resumes/${resumeId}/versions/${versionId}/export?format=${format}`, `Resume.${format}`);
      toast(`Exported ${filename}`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setExporting(null);
    }
  };

  const acceptedCount = setDetail?.counts?.accepted || 0;
  const applied = !!setDetail?.applied_version_id;
  const appliedInfo = setDetail?.applied_version || (appliedVersion ? { id: appliedVersion.id, version_number: appliedVersion.version_number, quality: { score: appliedVersion.quality?.score, grade: appliedVersion.quality?.grade } } : null);
  const visibleRoleOptions = useMemo(() => industryRoles, [industryRoles]);

  return (
    <div className="stack-lg">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="page-eyebrow"><Sparkles size={13} /> Resume Studio</div>
          <h1 className="page-title">Tailor your resume — one reviewable change at a time</h1>
          <p className="page-sub">Generate grounded suggestions for a role, industry or specific job. Accept, edit or reject each proposal. Applying accepted changes creates a new version; your original resume is never overwritten.</p>
        </div>
        <div className="page-actions">
          <Badge tone="green"><ShieldCheck size={12} /> Originals preserved</Badge>
          <Badge tone="indigo"><GitCompare size={12} /> Revision history</Badge>
        </div>
      </div>

      <div className="grid grid-2-1" style={{ alignItems: "start" }}>
        {/* Left: builder + sets */}
        <div className="stack-lg" style={{ minWidth: 0 }}>
          <Card>
            <CardHead title="1 · Choose the base resume" sub="Suggestions are generated against this version. Nothing is changed until you accept and apply." icon={<FileText size={17} color={PALETTE.indigo600} />} />
            {resumesRes.loading && !resumesRes.data ? <Loading compact /> : resumes.length === 0 ? (
              <Callout kind="warn">
                You have no resume yet. <Link to="/resume" className="btn-link">Upload one or build from your profile →</Link>
              </Callout>
            ) : (
              <div className="form-grid">
                <Field label="Resume">
                  <select className="select" value={baseResumeId} onChange={(e) => { setBaseResumeId(e.target.value); setBaseVersionId(""); }}>
                    {resumes.map((r: any) => <option key={r.id} value={r.id}>{r.title}{r.is_master ? " (master)" : ""}</option>)}
                  </select>
                </Field>
                <Field label="Version">
                  <select className="select" value={baseVersionId} onChange={(e) => setBaseVersionId(e.target.value)}>
                    {baseVersions.map((v: any) => <option key={v.id} value={v.id}>v{v.version_number} · {v.label} · quality {v.quality_score ?? "—"}</option>)}
                  </select>
                </Field>
              </div>
            )}
          </Card>

          <Card>
            <CardHead title="2 · Choose what to tailor for" sub="Target skills determine the summary focus and which evidenced skills are added." icon={<Target size={17} color={PALETTE.teal} />} />
            <Tabs
              tabs={[
                { id: "role" as const, label: "Target role", icon: <BriefcaseBusiness /> },
                { id: "industry" as const, label: "Target industry", icon: <Building2 /> },
                { id: "job" as const, label: "Specific job", icon: <Target /> },
              ]}
              active={targetType}
              onChange={(t) => { setTargetType(t); setFormError(null); }}
            />
            <div className="mt-2">
              {targetType === "role" && (
                <div className="form-grid">
                  <Field label="Target role title" hint="Any title works — e.g. 'Data Analyst', 'Charge Nurse', 'Operations Manager'.">
                    <input className="input" value={roleTitle} onChange={(e) => setRoleTitle(e.target.value)} placeholder="e.g. Senior Validation Engineer" />
                  </Field>
                  <Field label="Industry context" optional hint="Choose an industry to use its role profile skills when the title matches.">
                    <select className="select" value={roleIndustryId} onChange={(e) => setRoleIndustryId(e.target.value)}>
                      <option value="">No specific industry</option>
                      {industries.map((i: any) => <option key={i.id} value={i.id}>{i.name}</option>)}
                    </select>
                  </Field>
                </div>
              )}
              {targetType === "industry" && (
                <div className="form-grid">
                  <Field label="Target industry">
                    <select className="select" value={industryId} onChange={(e) => { setIndustryId(e.target.value); setIndustryRole(""); }}>
                      {industries.map((i: any) => <option key={i.id} value={i.id}>{i.name}</option>)}
                    </select>
                  </Field>
                  <Field label="Target role within industry" optional hint="Leave as general industry for broader wording.">
                    <select className="select" value={industryRole} onChange={(e) => setIndustryRole(e.target.value)}>
                      <option value="">General industry</option>
                      {visibleRoleOptions.map((r) => <option key={r} value={r}>{r}</option>)}
                    </select>
                  </Field>
                </div>
              )}
              {targetType === "job" && (
                jobs.length === 0 ? (
                  <Callout kind="info">No saved jobs yet. <Link to="/jobs" className="btn-link">Add a job in Job Matching →</Link> then come back to tailor for it.</Callout>
                ) : (
                  <Field label="Saved job" hint="Suggestions use this job's required and preferred skills, and unevidenced keywords are reported as gaps rather than inserted.">
                    <select className="select" value={jobId} onChange={(e) => setJobId(e.target.value)}>
                      <option value="">Select a job…</option>
                      {jobs.map((j: any) => <option key={j.id} value={j.id}>{j.title} · {j.employer}{j.latest_match ? ` · match ${j.latest_match.overall_score}` : ""}</option>)}
                    </select>
                  </Field>
                )
              )}
            </div>
            {formError && <div className="mt-2"><ErrorBanner message={formError} /></div>}
            <div className="row mt-3">
              <Button variant="primary" size="lg" onClick={generate} loading={generating} disabled={!baseResumeId || !baseVersionId}><Sparkles /> Generate reviewable proposals</Button>
              <span className="tiny faint">Uses the active AI engine shown in the top bar — the free built-in engine by default.</span>
            </div>
          </Card>

          <Card>
            <CardHead title="Review proposals & apply" sub="Only accepted changes are applied — to a brand-new version." icon={<GitCompare size={17} color={PALETTE.indigo500} />} />
            {setLoading && !setDetail ? (
              <Loading label="Loading change set…" />
            ) : setError ? (
              <ErrorBanner message={setError} onRetry={() => params.get("set") && loadSet(params.get("set") as string)} />
            ) : !setDetail ? (
              <EmptyState icon={<Sparkles />} title="No tailoring proposals selected" description="Generate a set above, or pick a previous change set from the list on the right to review or re-open it." />
            ) : (
              <div className="stack">
                <div className="between" style={{ alignItems: "flex-start" }}>
                  <div className="grow">
                    <div className="row" style={{ gap: 6 }}>
                      <EngineBadge engine={setDetail.generated_by} />
                      <Badge tone="neutral">Base: {setDetail.base_version ? `v${setDetail.base_version.version_number} · ${setDetail.base_version.label}` : "—"}</Badge>
                      {applied && <Badge tone="green"><CheckCircle2 size={11} /> Applied</Badge>}
                    </div>
                    <h3 style={{ fontSize: 18, marginTop: 6 }}>{setDetail.title}</h3>
                    <div className="muted small mt-1">Created {formatDate(setDetail.created_at)} · {setDetail.counts.total} proposal{setDetail.counts.total === 1 ? "" : "s"} · {setDetail.counts.accepted} accepted · {setDetail.counts.rejected} rejected{setDetail.counts.edited ? ` · ${setDetail.counts.edited} edited` : ""}</div>
                  </div>
                  <Button size="sm" variant="ghost" onClick={() => refreshSet(setDetail.id)} title="Refresh from server"><RefreshCw /></Button>
                </div>

                {applied && appliedInfo && (
                  <Callout kind="success">
                    <div className="between">
                      <div>
                        <strong>Applied as v{appliedInfo.version_number}.</strong> Your base version {setDetail.base_version ? `v${setDetail.base_version.version_number}` : ""} is unchanged and remains in revision history. This set is now locked.
                        {appliedInfo.quality?.score != null && <> New quality score: <strong>{appliedInfo.quality.score} ({appliedInfo.quality.grade})</strong>.</>}
                      </div>
                      <div className="row" style={{ gap: 6 }}>
                        <Button size="sm" onClick={() => exportVersion(setDetail.resume_id, appliedInfo.id, "docx")} loading={exporting === `${appliedInfo.id}-docx`}><Download /> DOCX</Button>
                        <Button size="sm" onClick={() => exportVersion(setDetail.resume_id, appliedInfo.id, "pdf")} loading={exporting === `${appliedInfo.id}-pdf`}><Download /> PDF</Button>
                        <Link to="/resume"><Button size="sm" variant="primary">Open in Resume Intelligence <ArrowRight /></Button></Link>
                      </div>
                    </div>
                  </Callout>
                )}

                {!applied && (
                  <div className="between" style={{ background: PALETTE.indigoTint, border: `1px solid ${PALETTE.indigo200}`, borderRadius: 13, padding: "11px 13px" }}>
                    <div className="small">
                      <strong>{acceptedCount} accepted</strong> change{acceptedCount === 1 ? "" : "s"} ready to apply{setDetail.counts.proposed > 0 ? ` · ${setDetail.counts.proposed} still awaiting your review` : ""}.
                      <div className="tiny muted mt-1">Applying creates a new version with the next version number. Unaccepted or rejected proposals are not applied.</div>
                    </div>
                    <Button variant="success" size="lg" onClick={applyAccepted} loading={applying} disabled={acceptedCount === 0}><CheckCircle2 /> Apply {acceptedCount} accepted change{acceptedCount === 1 ? "" : "s"}</Button>
                  </div>
                )}
                {applyError && <ErrorBanner message={applyError} />}

                {(setDetail.notes?.length > 0 || setDetail.keyword_gaps?.length > 0) && (
                  <div className="stack-sm">
                    {setDetail.notes?.map((n: string, i: number) => (
                      <div key={i} className="callout callout-neutral"><Info size={15} /><div className="small">{n}</div></div>
                    ))}
                    {setDetail.keyword_gaps?.length > 0 && (
                      <div className="evidence-box">
                        <div className="ev-label"><Lightbulb size={11} /> Keywords in the target not added to your resume ({setDetail.keyword_gaps.length})</div>
                        <div className="row" style={{ gap: 6 }}>
                          {setDetail.keyword_gaps.map((g: any) => <span className="chip" key={g.skill} title={g.note} style={{ background: PALETTE.warningSoft, borderColor: PALETTE.warningBorder, color: PALETTE.warningDark }}>{g.skill}</span>)}
                        </div>
                        <div className="tiny muted mt-1">These were deliberately <strong>not</strong> inserted because no evidence supports them yet. Learn them (see Skills Gap Analysis) before claiming them.</div>
                      </div>
                    )}
                  </div>
                )}

                {/* Changes */}
                <div className="stack">
                  {setDetail.changes.length === 0 && (
                    <Callout kind="info">No grounded changes were generated for this target — your resume already looks well aligned. Try another target, or enrich your evidence bank and regenerate.</Callout>
                  )}
                  {setDetail.changes.map((c: any, idx: number) => {
                    const meta = CHANGE_META[c.change_type] || { label: c.change_type, tone: "neutral" as Tone };
                    const sm = STATUS_META[c.status];
                    const editing = editingId === c.id;
                    const editable = c.change_type !== "remove_bullet";
                    return (
                      <div className={`change-card ${c.status}`} key={c.id}>
                        <div className="change-head">
                          <div className="row" style={{ gap: 6 }}>
                            <span className="tiny faint strong">#{idx + 1}</span>
                            <Badge tone={meta.tone}>{meta.label}</Badge>
                            <span className="small strong">{c.target_label || c.section}</span>
                            <span className="tiny faint mono">{c.target_path}</span>
                          </div>
                          <div className="row" style={{ gap: 6 }}>
                            {c.change_type !== "add_skill" && <GroundingBadge change={c} />}
                            {c.edited && <Badge tone="violet"><Pencil size={10} /> Edited by you</Badge>}
                            <EngineBadge engine={c.generated_by} />
                            <Badge tone={sm.tone}>{sm.label}</Badge>
                          </div>
                        </div>
                        <div className="change-body">
                          {editing ? (
                            <div className="stack-sm">
                              <Field label="Edit the proposed text" hint="You can change wording freely. Grounding is re-checked and numbers you add are flagged for your review.">
                                <textarea className="textarea" rows={c.change_type === "rewrite_summary" ? 6 : 3} value={editText} onChange={(e) => setEditText(e.target.value)} />
                              </Field>
                              <div className="row">
                                <Button size="sm" variant="success" loading={busyChange === c.id} onClick={() => review(c, "accept", editText)}><Check /> Save edits & accept</Button>
                                <Button size="sm" variant="ghost" onClick={() => setEditingId(null)}>Cancel</Button>
                              </div>
                            </div>
                          ) : c.change_type === "add_skill" ? (
                            <div className="diff-box">
                              <div className="diff-label">Proposed addition</div>
                              <span>Add skill <span className="diff-add">{c.proposed_text}</span> to the <strong>{c.target_label || "Skills"}</strong> category.</span>
                            </div>
                          ) : c.change_type === "remove_bullet" ? (
                            <div className="diff-box">
                              <div className="diff-label">Proposed removal</div>
                              <span className="diff-del">{c.original_text}</span>
                            </div>
                          ) : (
                            <div className="diff-box">
                              <div className="diff-label">Original → proposed {c.status === "accepted" ? "(accepted wording)" : ""}</div>
                              <DiffText original={c.original_text} proposed={c.proposed_text} />
                            </div>
                          )}
                          <div className="small muted mt-2"><strong>Why:</strong> {c.rationale}</div>
                          {c.evidence?.length > 0 && (
                            <details style={{ marginTop: 6 }}>
                              <summary className="tiny faint" style={{ cursor: "pointer" }}>Supporting evidence ({c.evidence.length})</summary>
                              <div className="stack-sm mt-1" style={{ gap: 5 }}>
                                {c.evidence.map((e: string, i: number) => <div key={i} className="evidence-box small">{e}</div>)}
                              </div>
                            </details>
                          )}
                          {c.grounding && !c.grounding.passed && (
                            <div className="callout callout-warn mt-2 tiny">
                              <AlertTriangle size={14} />
                              <div>The text contains numbers that do not appear in your source content: <strong>{(c.grounding.new_numbers || []).join(", ")}</strong>. If these are not accurate, edit or reject this change before applying.</div>
                            </div>
                          )}
                        </div>
                        {!applied && (
                          <div className="change-foot">
                            {c.status === "proposed" && (
                              <>
                                <Button size="sm" variant="success" loading={busyChange === c.id} onClick={() => review(c, "accept")}><Check /> Accept</Button>
                                {editable && <Button size="sm" onClick={() => { setEditingId(c.id); setEditText(c.proposed_text); }}><Pencil /> Edit & accept</Button>}
                                <Button size="sm" variant="danger" loading={busyChange === c.id} onClick={() => review(c, "reject")}><X /> Reject</Button>
                                <span className="tiny faint" style={{ marginLeft: "auto" }}>Nothing changes until you apply accepted items.</span>
                              </>
                            )}
                            {c.status === "accepted" && (
                              <>
                                {editable && <Button size="sm" onClick={() => { setEditingId(c.id); setEditText(c.proposed_text); }}><Pencil /> Edit</Button>}
                                <Button size="sm" variant="ghost" loading={busyChange === c.id} onClick={() => review(c, "reset")}><RotateCcw /> Reset to proposal</Button>
                                <Button size="sm" variant="danger" loading={busyChange === c.id} onClick={() => review(c, "reject")}><X /> Reject</Button>
                                <span className="tiny" style={{ marginLeft: "auto", color: PALETTE.successDark }}><CheckCircle2 size={12} style={{ verticalAlign: "-2px" }} /> Will be applied to a new version</span>
                              </>
                            )}
                            {c.status === "rejected" && (
                              <>
                                <Button size="sm" loading={busyChange === c.id} onClick={() => review(c, "reset")}><RotateCcw /> Reset to proposal</Button>
                                <span className="tiny faint" style={{ marginLeft: "auto" }}><XCircle size={12} style={{ verticalAlign: "-2px" }} /> Rejected — will not be applied</span>
                              </>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </Card>
        </div>

        {/* Right rail */}
        <div className="stack-lg" style={{ position: "sticky", top: 84 }}>
          <Card>
            <CardHead title="Previous change sets" sub="Click to review or revisit" icon={<History size={17} color={PALETTE.textSecondary} />} actions={<Button size="sm" variant="ghost" onClick={() => setsRes.reload()} title="Refresh"><RefreshCw /></Button>} />
            {setsRes.loading && !setsRes.data ? <Loading compact /> : changeSets.length === 0 ? (
              <div className="muted small">No proposal sets yet. Generate your first one on the left.</div>
            ) : (
              <div className="stack-sm">
                {changeSets.map((s: any) => (
                  <button key={s.id} onClick={() => { setParams({ set: s.id }); loadSet(s.id); }} className="list-row" style={{ border: `1px solid ${setDetail?.id === s.id ? PALETTE.indigo300 : "var(--border)"}`, background: setDetail?.id === s.id ? PALETTE.indigo50 : PALETTE.surface, borderRadius: 12, textAlign: "left", width: "100%", alignItems: "flex-start" }}>
                    <div className="grow">
                      <div className="strong small">{s.target_label}</div>
                      <div className="row mt-1" style={{ gap: 5 }}>
                        <Badge tone={s.generated_by === "builtin" ? "neutral" : "violet"}>{s.generated_by === "builtin" ? "Built-in" : "AI-assisted"}</Badge>
                        {s.applied_version_id ? <Badge tone="green">Applied</Badge> : <Badge tone="amber">{s.counts.accepted}/{s.counts.total} accepted</Badge>}
                      </div>
                      <div className="tiny faint mt-1">{timeAgo(s.created_at)} · {s.counts.total} proposal{s.counts.total === 1 ? "" : "s"}</div>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </Card>

          <Card>
            <CardHead title="Reviewer's checklist" icon={<BadgeCheck size={17} color={PALETTE.teal} />} />
            <div className="stack-sm small muted">
              <div>• <strong>Read every change.</strong> Suggestions are generated from your evidence, but you know your work best.</div>
              <div>• <strong>Watch the grounding badges.</strong> Green “Grounded” means every number in the proposed text exists in your source content. Red means a number needs your verification.</div>
              <div>• <strong>Never accept a skill you cannot defend.</strong> Unevidenced keywords are listed as gaps and are never inserted automatically.</div>
              <div>• <strong>No invented metrics.</strong> The built-in engine never adds numbers; AI rewrites with new numbers or entities are rejected automatically.</div>
              <div>• <strong>Originals stay intact.</strong> Applying accepted changes creates a new version; the base version remains in revision history and can be reactivated anytime.</div>
            </div>
          </Card>

          <Card>
            <CardHead title="Export after applying" icon={<Download size={17} color={PALETTE.indigo600} />} />
            <p className="muted small">Once a change set is applied, download the new version as a formatted <strong>DOCX</strong> or <strong>PDF</strong>, ready to submit. You can also export any earlier version from Resume Intelligence.</p>
            <div className="row mt-2"><Link to="/resume"><Button size="sm" variant="primary"><FileText /> Open Resume Intelligence</Button></Link></div>
          </Card>
        </div>
      </div>
    </div>
  );
}
