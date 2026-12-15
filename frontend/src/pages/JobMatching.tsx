import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  BadgeCheck,
  BriefcaseBusiness,
  Building2,
  CheckCircle2,
  Clock,
  ExternalLink,
  FileText,
  Gauge,
  Globe,
  Info,
  ListChecks,
  MapPin,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Target,
  Trash2,
  TrendingUp,
  XCircle,
} from "lucide-react";
import { api, errorMessage } from "../api";
import { Badge, Button, Callout, Card, CardHead, EmptyState, ErrorBanner, Field, Loading, Modal, ProgressBar, ScoreRing, Tabs, toneForScore, useAsync, useToast, type Tone } from "../ui";
import { formatDate, sourceLabel, timeAgo } from "../format";
import { PALETTE } from "../theme";

type TabId = "saved" | "paste" | "search";

function freshnessTone(f: any): Tone {
  if (!f) return "neutral";
  if (f.status === "expired" || f.status === "inaccessible") return "rose";
  if (f.stale || f.status === "unverified") return "amber";
  return "green";
}

/* ------------------------------------------------------------------ */
/* Add-job-by-paste form                                               */
/* ------------------------------------------------------------------ */
function PasteJobForm({ onCreated, onCancel }: { onCreated: (job: any) => void; onCancel: () => void }) {
  const { toast } = useToast();
  const [form, setForm] = useState({ employer: "", title: "", location: "", employment_type: "", source_url: "", valid_through: "", description: "" });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (patch: Record<string, string>) => setForm((f) => ({ ...f, ...patch }));
  const words = form.description.trim() ? form.description.trim().split(/\s+/).length : 0;

  const submit = async () => {
    if (!form.employer.trim() || !form.title.trim()) {
      setError("Employer and job title are required.");
      return;
    }
    if (form.description.trim().length < 40) {
      setError("Paste the full job description (at least 40 characters) so skills, responsibilities and requirements can be extracted.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const payload: any = {
        employer: form.employer.trim(), title: form.title.trim(), location: form.location.trim(), employment_type: form.employment_type.trim(),
        description: form.description.trim(), source_type: "manual", source_url: form.source_url.trim(),
      };
      if (form.valid_through.trim()) payload.valid_through = form.valid_through.trim();
      const job = await api.post("/jobs", payload);
      toast(job.match_created ? `Job saved and matched — compatibility ${job.latest_match?.overall_score}/100.` : "Job saved. Upload a resume to run a compatibility match.", "success");
      onCreated(job);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="stack-lg">
      <Callout kind="neutral">
        <strong>Manual paste is always available</strong> — no network required. Pasted listings are marked <em>Unverified</em>: Futurionyx cannot confirm a pasted role is still open, so always verify with the employer. Analysis is strictly opt-in (the <em>Match</em> action).
      </Callout>
      <Card>
        <CardHead title="Paste a job description" sub="Capture the original description so requirements, skills and responsibilities can be extracted with excerpts." icon={<FileText size={17} color={PALETTE.indigo600} />} />
        <div className="form-grid">
          <Field label="Employer" hint="Company or organization name."><input className="input" value={form.employer} onChange={(e) => set({ employer: e.target.value })} placeholder="e.g. Example Health" /></Field>
          <Field label="Job title"><input className="input" value={form.title} onChange={(e) => set({ title: e.target.value })} placeholder="e.g. Registered Nurse - Medical-Surgical" /></Field>
          <Field label="Location" optional><input className="input" value={form.location} onChange={(e) => set({ location: e.target.value })} placeholder="City, Region · Remote" /></Field>
          <Field label="Employment type" optional>
            <select className="select" value={form.employment_type} onChange={(e) => set({ employment_type: e.target.value })}>
              <option value="">Not specified</option>
              <option>Full-time</option><option>Part-time</option><option>Contract</option><option>Temp-to-hire</option><option>Internship</option><option>Freelance</option>
            </select>
          </Field>
          <Field label="Original source URL" optional hint="Where the listing was found, if available."><input className="input" value={form.source_url} onChange={(e) => set({ source_url: e.target.value })} placeholder="https://…" /></Field>
          <Field label="Closing date (if stated)" optional hint="If this date has passed, the listing is flagged as expired."><input className="input" type="date" value={form.valid_through} onChange={(e) => set({ valid_through: e.target.value })} /></Field>
          <Field label="Job description" hint="Paste everything: responsibilities, requirements, preferred qualifications. Headings like 'Requirements:' improve extraction." className="span-2">
            <textarea className="textarea" rows={14} value={form.description} onChange={(e) => set({ description: e.target.value })} placeholder="Paste the job description here…" style={{ minHeight: 240, fontFamily: "inherit" }} />
          </Field>
        </div>
        <div className="between mt-1">
          <span className="tiny faint">{form.description.length} characters · ~{words} words · {words < 40 ? "at least ~60 words recommended" : "good length for analysis"}</span>
        </div>
        {error && <div className="mt-2"><ErrorBanner message={error} /></div>}
        <div className="row mt-3">
          <Button variant="primary" size="lg" onClick={submit} loading={saving}><Target /> Save job & analyse match</Button>
          <Button onClick={onCancel} disabled={saving}>Cancel</Button>
        </div>
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Live job search tab                                                 */
/* ------------------------------------------------------------------ */
function SearchJobsTab({ existingUrls, onSaved, onPasteFallback }: { existingUrls: Set<string>; onSaved: (job: any) => void; onPasteFallback: () => void }) {
  const { toast } = useToast();
  const [query, setQuery] = useState("");
  const [location, setLocation] = useState("");
  const [source, setSource] = useState<"arbeitnow" | "remotive">("arbeitnow");
  const [limit, setLimit] = useState(8);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<any | null>(null);
  const [savingUrl, setSavingUrl] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);

  const search = async () => {
    if (query.trim().length < 2) {
      setError("Enter a job title or keywords (at least 2 characters).");
      return;
    }
    setSearching(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.post("/jobs/search", { query: query.trim(), location: location.trim() || null, source, limit });
      setResult(res);
      if (!res.results?.length) toast("No matching listings were returned. Try broader keywords or another location.", "info");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSearching(false);
    }
  };

  const saveResult = async (r: any) => {
    setSavingUrl(r.source_url || r.title);
    try {
      const job = await api.post("/jobs", {
        employer: r.employer, title: r.title, location: r.location, employment_type: r.employment_type, description: r.description,
        source_type: "research", source_name: r.source_name, source_url: r.source_url, retrieved_at: r.retrieved_at,
        posted_at: r.posted_at || null, valid_through: r.valid_through || null, status: r.status, status_note: r.status_note,
      });
      toast(job.match_created ? `Saved "${job.title}" — compatibility ${job.latest_match?.overall_score}/100.` : `Saved "${job.title}". Upload a resume to match it.`, "success");
      onSaved(job);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setSavingUrl(null);
    }
  };

  return (
    <div className="stack-lg">
      <Callout kind="warn">
        <strong>Live research is best-effort.</strong> Searches send only your keywords and location to the selected public job board (never your resume or profile). Listings come from those boards as-is; <strong>availability is not guaranteed</strong>, and every result records its source, URL and retrieval date. If a source is unavailable, paste the job description manually instead.
      </Callout>
      <Card>
        <CardHead title="Search public job boards" sub="Find real listings, review them, then save the ones worth analysing." icon={<Search size={17} color={PALETTE.indigo600} />} />
        <div className="form-grid">
          <Field label="Keywords / job title"><input className="input" value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()} placeholder="e.g. validation engineer, registered nurse, data analyst" /></Field>
          <Field label="Location" optional hint="City or country. Remote roles are kept even when they differ from the location filter."><input className="input" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Munich, Germany, Remote" /></Field>
          <Field label="Job board">
            <select className="select" value={source} onChange={(e) => setSource(e.target.value as any)}>
              <option value="arbeitnow">Arbeitnow — public job board API (free)</option>
              <option value="remotive">Remotive — remote jobs API (free)</option>
            </select>
          </Field>
          <Field label="Max results">
            <select className="select" value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
              {[5, 8, 12, 20].map((n) => <option key={n} value={n}>{n} listings</option>)}
            </select>
          </Field>
        </div>
        <div className="row mt-3">
          <Button variant="primary" onClick={search} loading={searching}><Search /> Search job boards</Button>
        </div>
      </Card>

      {error && (
        <div className="stack-sm">
          <ErrorBanner message={error} onRetry={search} />
          <Callout kind="info"><strong>Research unavailable?</strong> You can still analyse any job by pasting its description. <button className="btn-link" onClick={onPasteFallback}>Go to manual paste →</button></Callout>
        </div>
      )}
      {searching && <Card><Loading label="Searching live job boards…" /></Card>}

      {result && (
        <Card>
          <CardHead
            title={`${result.results.length} listing${result.results.length === 1 ? "" : "s"} from ${result.source_label}`}
            sub={`Retrieved ${formatDate(result.retrieved_at)} · ${result.total_considered} listings scanned · ranked by keyword relevance to "${query}"`}
            icon={<Globe size={17} color={PALETTE.teal} />}
          />
          {result.results.length === 0 ? (
            <EmptyState icon={<Search />} title="No results matched" description="No listings from this source matched your keywords right now. Try broader terms, remove the location filter, or paste a job description manually." action={<Button onClick={onPasteFallback}>Paste a job description</Button>} />
          ) : (
            <div className="stack-sm">
              {result.results.map((r: any, i: number) => {
                const saved = existingUrls.has(r.source_url);
                return (
                  <div key={`${r.source_url}-${i}`} style={{ border: "1px solid var(--border)", borderRadius: 14, padding: "13px 15px", background: PALETTE.surface }}>
                    <div className="between" style={{ alignItems: "flex-start" }}>
                      <div className="grow">
                        <div className="row" style={{ gap: 7 }}>
                          <Badge tone="teal">{r.source_name}</Badge>
                          <Badge tone={freshnessTone(r.freshness)}>{r.freshness?.label || "Listed at retrieval"}</Badge>
                          {saved && <Badge tone="green"><CheckCircle2 size={11} /> Saved</Badge>}
                        </div>
                        <div className="strong mt-2" style={{ fontSize: 15 }}>{r.title}</div>
                        <div className="muted small">{r.employer}{r.location ? ` · ${r.location}` : ""}{r.employment_type ? ` · ${r.employment_type}` : ""}</div>
                        <div className="tiny faint mt-1">Posted {r.posted_at || "date unknown"} · retrieved {formatDate(r.retrieved_at)} · {r.freshness?.note}</div>
                      </div>
                      <div className="row" style={{ gap: 6 }}>
                        {r.source_url && <a href={r.source_url} target="_blank" rel="noreferrer noopener"><Button size="sm" variant="ghost" title="Open the original listing"><ExternalLink /> Original</Button></a>}
                        <Button size="sm" variant={saved ? "secondary" : "primary"} onClick={() => saveResult(r)} loading={savingUrl === (r.source_url || r.title)}>{saved ? "Save again" : "Save & analyse"}</Button>
                      </div>
                    </div>
                    <details className="mt-2" open={expanded === r.source_url} onToggle={(e) => setExpanded((e.target as HTMLDetailsElement).open ? r.source_url : null)}>
                      <summary className="tiny faint" style={{ cursor: "pointer" }}>View description snippet ({r.description?.length || 0} chars)</summary>
                      <div className="pre-wrap small muted mt-2" style={{ maxHeight: 220, overflow: "auto", background: PALETTE.surfaceTint, border: "1px solid var(--border)", borderRadius: 10, padding: 10 }}>{r.description?.slice(0, 2500)}{r.description?.length > 2500 ? "…" : ""}</div>
                    </details>
                  </div>
                );
              })}
            </div>
          )}
          <div className="tiny faint mt-2">{result.notes?.join(" ")}</div>
        </Card>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Main page                                                           */
/* ------------------------------------------------------------------ */
export default function JobMatching() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const jobsRes = useAsync(() => api.get("/jobs"), []);
  const [jobs, setJobs] = useState<any[]>([]);
  const [tab, setTab] = useState<TabId>("saved");
  const [selectedId, setSelectedId] = useState<string | null>(params.get("job"));
  const [detail, setDetail] = useState<any | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [matching, setMatching] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    const list = jobsRes.data?.jobs || [];
    setJobs(list);
    if (!selectedId && list.length) setSelectedId(list[0].id);
  }, [jobsRes.data, selectedId]);

  const loadDetail = useCallback(async (jobId: string) => {
    setDetailLoading(true);
    setDetailError(null);
    try {
      setDetail(await api.get(`/jobs/${jobId}`));
    } catch (err) {
      setDetailError(errorMessage(err));
      setDetail(null);
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    if (selectedId) loadDetail(selectedId);
    else setDetail(null);
  }, [selectedId, loadDetail]);

  const selectJob = (id: string) => {
    setSelectedId(id);
    setParams({ job: id });
    setTab("saved");
  };

  const refreshAll = async (preferJobId?: string) => {
    const res = await api.get("/jobs");
    setJobs(res.jobs || []);
    const nextId = preferJobId || selectedId || res.jobs?.[0]?.id || null;
    if (preferJobId) {
      setSelectedId(preferJobId);
      setParams({ job: preferJobId });
    }
    if (nextId) await loadDetail(nextId);
    jobsRes.reload();
  };

  const runMatch = async () => {
    if (!detail) return;
    setMatching(true);
    try {
      const res = await api.post(`/jobs/${detail.id}/match`, {});
      toast(`Match updated — compatibility ${res.overall_score}/100 (${res.label}).`, "success");
      await refreshAll(detail.id);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setMatching(false);
    }
  };

  const deleteJob = async () => {
    if (!detail) return;
    setDeleting(true);
    try {
      await api.del(`/jobs/${detail.id}`);
      toast("Job and its match history deleted.", "success");
      setDeleteOpen(false);
      setDetail(null);
      setSelectedId(null);
      setParams({});
      await refreshAll();
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setDeleting(false);
    }
  };

  const existingUrls = useMemo(() => new Set(jobs.map((j) => j.source_url).filter(Boolean)), [jobs]);
  const report = detail?.latest_match?.report;
  const dims = report?.dimensions || [];
  const rq = report?.resume_quality;

  const tabs: Array<{ id: TabId; label: string; icon: React.ReactNode; count?: number }> = [
    { id: "saved", label: "Saved jobs & matches", icon: <BriefcaseBusiness />, count: jobs.length },
    { id: "paste", label: "Paste a job", icon: <FileText /> },
    { id: "search", label: "Search live job boards", icon: <Globe /> },
  ];

  return (
    <div className="stack-lg">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="page-eyebrow"><Target size={13} /> Job Matching</div>
          <h1 className="page-title">See how a real job lines up with your evidence</h1>
          <p className="page-sub">Every match is a transparent Futurionyx analytical report across eight weighted dimensions — with explanations, matched evidence, missing qualifications and transferable bridges. Never an ATS score; never a guarantee.</p>
        </div>
        <Tabs tabs={tabs} active={tab} onChange={(t) => setTab(t)} />
      </div>

      {tab === "paste" && (
        <PasteJobForm
          onCreated={(job) => { setTab("saved"); setSelectedId(job.id); setParams({ job: job.id }); jobsRes.reload(); loadDetail(job.id); setJobs((prev) => [job, ...prev.filter((j) => j.id !== job.id)]); }}
          onCancel={() => setTab("saved")}
        />
      )}
      {tab === "search" && (
        <SearchJobsTab
          existingUrls={existingUrls}
          onSaved={(job) => { setJobs((prev) => [job, ...prev.filter((j) => j.id !== job.id)]); jobsRes.reload(); jobsRes.reload(); setTab("saved"); setSelectedId(job.id); setParams({ job: job.id }); loadDetail(job.id); }}
          onPasteFallback={() => setTab("paste")}
        />
      )}

      {tab === "saved" && (
        <>
          {jobsRes.error && <ErrorBanner message={jobsRes.error} onRetry={jobsRes.reload} />}
          {jobsRes.loading && !jobsRes.data ? (
            <Loading label="Loading saved jobs…" />
          ) : jobs.length === 0 ? (
            <Card>
              <EmptyState
                icon={<BriefcaseBusiness />}
                title="No jobs saved yet"
                description="Paste a job description from any source, or search public job boards for live listings. You can also try a sample-style description from a role you are targeting."
                action={<div className="row" style={{ justifyContent: "center" }}><Button variant="primary" onClick={() => setTab("paste")}><FileText /> Paste a job description</Button><Button onClick={() => setTab("search")}><Globe /> Search job boards</Button></div>}
              />
            </Card>
          ) : (
            <div className="grid grid-1-2" style={{ alignItems: "start" }}>
              {/* Saved list */}
              <div className="stack-sm">
                <div className="between" style={{ padding: "0 2px" }}>
                  <span className="small strong">{jobs.length} saved job{jobs.length === 1 ? "" : "s"}</span>
                  <div className="row" style={{ gap: 6 }}>
                    <Button size="sm" variant="ghost" onClick={() => refreshAll()} title="Refresh"><RefreshCw /></Button>
                    <Button size="sm" variant="primary" onClick={() => setTab("paste")}><FileText /> Add job</Button>
                  </div>
                </div>
                {jobs.map((j) => {
                  const active = j.id === selectedId;
                  const m = j.latest_match;
                  return (
                    <div key={j.id} className={`resume-card ${active ? "active" : ""}`} onClick={() => selectJob(j.id)} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && selectJob(j.id)}>
                      <div className="between" style={{ alignItems: "flex-start" }}>
                        <div className="grow">
                          <div className="strong" style={{ fontSize: 14 }}>{j.title}</div>
                          <div className="muted small">{j.employer}{j.location ? ` · ${j.location}` : ""}</div>
                        </div>
                        {m ? <ScoreRing score={m.overall_score} size={50} stroke={5} /> : <Badge tone="neutral">Not matched</Badge>}
                      </div>
                      <div className="row mt-2" style={{ gap: 5 }}>
                        {m && <Badge tone={toneForScore(m.overall_score)}>{m.label}</Badge>}
                        <Badge tone={freshnessTone(j.freshness)}>{j.freshness?.label || j.status_label}</Badge>
                        <Badge tone="neutral">{j.source_type === "research" ? j.source_name || "Job board" : "Pasted"}</Badge>
                      </div>
                      {m?.top_missing?.length > 0 && <div className="tiny faint mt-1">Gaps: {m.top_missing.join(", ")}</div>}
                      <div className="tiny faint mt-1">Added {timeAgo(j.created_at)}</div>
                    </div>
                  );
                })}
              </div>

              {/* Detail */}
              <div className="stack-lg" style={{ minWidth: 0 }}>
                {detailLoading && !detail && <Card><Loading label="Loading job match report…" /></Card>}
                {detailError && <ErrorBanner message={detailError} onRetry={() => selectedId && loadDetail(selectedId)} />}
                {detail && !detailLoading && (
                  <>
                    <Card>
                      <div className="between" style={{ alignItems: "flex-start" }}>
                        <div className="grow">
                          <div className="row" style={{ gap: 6 }}>
                            <Badge tone={freshnessTone(detail.freshness)}>{detail.freshness?.label || detail.status_label}</Badge>
                            <Badge tone="neutral">{detail.source_type === "research" ? `Live source: ${detail.source_name}` : "Manual paste"}</Badge>
                            <Badge tone="neutral">Retrieved {formatDate(detail.retrieved_at)}</Badge>
                          </div>
                          <h2 style={{ fontSize: 22, marginTop: 7 }}>{detail.title}</h2>
                          <div className="muted" style={{ fontWeight: 550 }}>{detail.employer}{detail.location ? ` · ${detail.location}` : ""}{detail.employment_type ? ` · ${detail.employment_type}` : ""}</div>
                          <div className="row mt-2" style={{ gap: 8 }}>
                            {detail.source_url && <a href={detail.source_url} target="_blank" rel="noreferrer noopener" className="btn-link small"><ExternalLink size={13} style={{ verticalAlign: "-2px" }} /> Original source URL</a>}
                            {detail.posted_at && <span className="tiny faint">Posted {detail.posted_at}</span>}
                            {detail.valid_through && <span className="tiny faint">Closes {detail.valid_through}</span>}
                          </div>
                        </div>
                        <div className="row" style={{ gap: 6 }}>
                          <Button size="sm" onClick={runMatch} loading={matching}><RefreshCw /> Re-analyse match</Button>
                          <Button size="sm" variant="primary" onClick={() => navigate(`/studio?target=job&job=${detail.id}`)}><Sparkles /> Tailor resume</Button>
                          <Button size="sm" variant="ghost" onClick={() => setDeleteOpen(true)} title="Delete job"><Trash2 /></Button>
                        </div>
                      </div>
                      <div className={`callout callout-${detail.freshness?.status === "expired" ? "danger" : detail.freshness?.stale || detail.source_type === "manual" ? "warn" : "neutral"} mt-3`}>
                        {detail.freshness?.status === "expired" ? <XCircle size={15} /> : <AlertTriangle size={15} />}
                        <div><strong>Availability:</strong> {detail.freshness?.note || detail.status_note}</div>
                      </div>
                    </Card>

                    {!detail.latest_match || !report ? (
                      <Card>
                        <EmptyState
                          icon={<Target />}
                          title="No match analysis yet"
                          description="Run an explainable compatibility analysis using your active master resume and evidence bank. If you have not uploaded a resume yet, add one first."
                          action={<div className="row" style={{ justifyContent: "center" }}><Button variant="primary" onClick={runMatch} loading={matching}><Target /> Analyse match now</Button><Link to="/resume"><Button>Go to Resume Intelligence</Button></Link></div>}
                        />
                      </Card>
                    ) : (
                      <>
                        {/* Two separate scores */}
                        <Card>
                          <CardHead title="Two different scores, side by side" sub="Resume quality describes your resume overall. Job compatibility describes fit for this specific role. Neither is an ATS score." icon={<Gauge size={17} color={PALETTE.indigo600} />} />
                          <div className="score-compare">
                            <div className="score-box">
                              <ScoreRing score={rq?.score} size={86} stroke={8} label={rq?.grade} />
                              <div>
                                <div className="tiny faint" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Resume quality</div>
                                <div className="score-num">{rq?.score ?? "—"}<span style={{ fontSize: 13, color: "var(--muted)", fontWeight: 600 }}> / 100</span></div>
                                <div className="muted small">{rq?.grade} · {rq?.grade_label}</div>
                                <div className="tiny faint mt-1">Same score as the Resume Intelligence report for this version.</div>
                              </div>
                            </div>
                            <div className="score-box surface-accent">
                              <ScoreRing score={detail.latest_match.overall_score} size={86} stroke={8} label="Match" />
                              <div>
                                <div className="tiny faint" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Job-specific compatibility</div>
                                <div className="score-num">{detail.latest_match.overall_score}<span style={{ fontSize: 13, color: "var(--muted)", fontWeight: 600 }}> / 100</span></div>
                                <div className="row" style={{ gap: 6 }}>
                                  <Badge tone={toneForScore(detail.latest_match.overall_score)}>{detail.latest_match.label}</Badge>
                                  <Badge tone={report.confidence === "high" ? "green" : report.confidence === "medium" ? "amber" : "rose"}>Confidence: {report.confidence}</Badge>
                                </div>
                              </div>
                            </div>
                          </div>
                          <div className="tiny faint mt-2">{report.confidence_note}</div>
                          <div className="row mt-2" style={{ gap: 6 }}>
                            <Badge tone="neutral">Resume: {report.resume?.resume_title} · v{report.resume?.version_number}</Badge>
                            <Badge tone="neutral">Analysed {formatDate(detail.latest_match.created_at)}</Badge>
                          </div>
                          <div className="callout callout-neutral mt-3"><Info size={15} /><div>{report.disclaimer}</div></div>
                        </Card>

                        {/* Missing qualifications */}
                        {report.missing_qualifications?.length > 0 && (
                          <Card>
                            <CardHead title={`Missing or unverified qualifications (${report.missing_qualifications.length})`} sub="Honest gaps — never hidden, and never filled with invented claims." icon={<AlertTriangle size={17} color={PALETTE.warning} />} />
                            <div className="stack-sm">
                              {report.missing_qualifications.map((q: any, i: number) => (
                                <div key={i} className="evidence-box" style={{ background: PALETTE.surface }}>
                                  <div className="row" style={{ gap: 6 }}>
                                    <Badge tone={q.importance === "required" ? "rose" : "amber"}>{q.importance}</Badge>
                                    <Badge tone="neutral">{q.type}</Badge>
                                    <span className="strong small">{q.item}</span>
                                  </div>
                                  <div className="small muted mt-1">{q.why}</div>
                                </div>
                              ))}
                            </div>
                          </Card>
                        )}

                        {/* Dimensions */}
                        <Card>
                          <CardHead title="Why this score? Dimension-by-dimension" sub="Weights sum to 100. Each dimension explains its score and shows the evidence used." icon={<ListChecks size={17} color={PALETTE.teal} />} />
                          <div className="stack-sm">
                            {dims.map((d: any) => {
                              const tone = d.percent >= 80 ? "green" : d.percent >= 60 ? "teal" : d.percent >= 40 ? "amber" : "rose";
                              return (
                                <div className="dimension-bar" key={d.key}>
                                  <div className="between" style={{ marginBottom: 5 }}>
                                    <div className="row" style={{ gap: 7 }}>
                                      <span className="strong" style={{ fontSize: 13.9 }}>{d.label}</span>
                                      <Badge tone="neutral">weight {d.weight}</Badge>
                                    </div>
                                    <div className="row" style={{ gap: 6 }}>
                                      <span className="small muted">{d.score} / {d.max_score}</span>
                                      <Badge tone={tone}>{Math.round(d.percent)}%</Badge>
                                    </div>
                                  </div>
                                  <ProgressBar value={d.percent} tone={tone} />
                                  <div className="small mt-1" style={{ lineHeight: 1.55 }}>{d.explanation}</div>
                                  {d.evidence?.length > 0 && (
                                    <details style={{ marginTop: 6 }}>
                                      <summary className="tiny faint" style={{ cursor: "pointer" }}>Evidence used ({d.evidence.length})</summary>
                                      <div className="stack-sm mt-2" style={{ gap: 6 }}>
                                        {d.evidence.map((e: any, i: number) => (
                                          <div key={i} className="evidence-box">
                                            <div className="strong tiny" style={{ color: PALETTE.textMuted }}>{e.text}</div>
                                            {e.detail && <div className="small muted mt-1">{e.detail}</div>}
                                          </div>
                                        ))}
                                      </div>
                                    </details>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        </Card>

                        {/* Skills & transferable */}
                        <div className="grid grid-2">
                          <Card>
                            <CardHead title="Skills alignment" sub={`${report.matched_skills.required.length} of ${detail.parsed_detail?.required_skills?.length || report.matched_skills.required.length + report.missing_required_skills.length} required skills evidenced`} icon={<BadgeCheck size={17} color={PALETTE.teal} />} />
                            <div className="stack-sm">
                              {report.matched_skills.required.map((m: any) => (
                                <div key={m.skill} className="between" style={{ alignItems: "flex-start" }}>
                                  <div className="grow">
                                    <div className="strong small"><CheckCircle2 size={13} color={PALETTE.teal} style={{ verticalAlign: "-2px", marginRight: 5 }} />{m.skill}{m.matched_via !== m.skill ? <span className="muted"> ← “{m.matched_via}”</span> : ""}</div>
                                    <div className="tiny faint">{m.status_label} — {m.evidence}</div>
                                  </div>
                                  <Badge tone={m.status === "inferred" ? "violet" : "green"}>{m.status_label.split(" ")[0]}{m.status === "inferred" ? " (70%)" : ""}</Badge>
                                </div>
                              ))}
                              {report.matched_skills.preferred.map((m: any) => (
                                <div key={`p-${m.skill}`} className="between" style={{ alignItems: "flex-start" }}>
                                  <div className="grow">
                                    <div className="strong small"><CheckCircle2 size={13} color={PALETTE.teal} style={{ verticalAlign: "-2px", marginRight: 5 }} />{m.skill} <span className="muted tiny">· preferred</span></div>
                                    <div className="tiny faint">{m.status_label} — {m.evidence}</div>
                                  </div>
                                  <Badge tone="teal">Matched</Badge>
                                </div>
                              ))}
                              {report.missing_required_skills.map((s: string) => (
                                <div key={`m-${s}`} className="between"><span className="small strong"><XCircle size={13} color={PALETTE.error} style={{ verticalAlign: "-2px", marginRight: 5 }} />{s}</span><Badge tone="rose">Not evidenced</Badge></div>
                              ))}
                              {report.missing_preferred_skills.map((s: string) => (
                                <div key={`mp-${s}`} className="between"><span className="small"><XCircle size={13} color={PALETTE.warning} style={{ verticalAlign: "-2px", marginRight: 5 }} />{s}</span><Badge tone="amber">Preferred · not evidenced</Badge></div>
                              ))}
                            </div>
                          </Card>

                          <Card>
                            <CardHead title="Transferable skills" sub="Where your existing experience bridges a gap" icon={<TrendingUp size={17} color={PALETTE.indigo500} />} />
                            {report.transferable_skills?.length ? (
                              <div className="stack-sm">
                                {report.transferable_skills.map((t: any, i: number) => (
                                  <div key={i} className="evidence-box" style={{ background: PALETTE.violetSoft, borderColor: PALETTE.violetBorder }}>
                                    <div className="row" style={{ gap: 6 }}>
                                      <span className="chip" style={{ padding: "2px 8px", fontSize: 12 }}>{t.from_skill}</span>
                                      <ArrowRight size={13} color={PALETTE.indigo400} />
                                      <span className="strong small" style={{ color: PALETTE.violetDark }}>{t.to_skill}</span>
                                      <Badge tone="violet">{Math.round((t.strength || 0) * 100)}% credit</Badge>
                                    </div>
                                    <div className="small muted mt-1">{t.why}</div>
                                  </div>
                                ))}
                              </div>
                            ) : (
                              <div className="muted small">No transferable bridges were needed or found for this role. Required skills are either directly evidenced or clearly missing.</div>
                            )}
                          </Card>
                        </div>

                        {/* Parsed job + original description */}
                        <Card>
                          <CardHead title="What was extracted from the job description" sub="Deterministic parsing — requirements, responsibilities and skills keep their source excerpts." icon={<FileText size={17} color={PALETTE.textSecondary} />} />
                          <div className="row mb-2" style={{ gap: 6 }}>
                            {detail.parsed?.min_years_experience != null && <Badge tone="indigo">Min. experience: {detail.parsed.min_years_experience}+ yrs</Badge>}
                            {detail.parsed?.seniority_label && <Badge tone="indigo">Seniority: {detail.parsed.seniority_label}</Badge>}
                            {detail.parsed?.education_level && <Badge tone="indigo">Education: {detail.parsed.education_level}</Badge>}
                            {detail.parsed?.industry_hint && <Badge tone="indigo">Industry: {detail.parsed.industry_hint.name}</Badge>}
                            <Badge tone="neutral">{(detail.parsed_detail?.required_qualifications || []).length} required · {(detail.parsed_detail?.preferred_qualifications || []).length} preferred · {(detail.parsed_detail?.responsibilities || []).length} responsibilities</Badge>
                          </div>
                          <div className="grid grid-2" style={{ gap: 14 }}>
                            <div>
                              <div className="tiny faint mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Required skills</div>
                              <div className="row" style={{ gap: 5 }}>{(detail.parsed_detail?.required_skills || []).map((s: any) => <span className="chip" key={s.name} style={{ padding: "2px 8px", fontSize: 12 }} title={s.excerpt}>{s.name}</span>)}</div>
                              <div className="tiny faint mt-2 mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Preferred skills</div>
                              <div className="row" style={{ gap: 5 }}>{(detail.parsed_detail?.preferred_skills || []).map((s: any) => <span className="chip" key={s.name} style={{ padding: "2px 8px", fontSize: 12, background: PALETTE.violetSoft, borderColor: PALETTE.violetBorder }} title={s.excerpt}>{s.name}</span>)}</div>
                              {(detail.parsed_detail?.certifications || []).length > 0 && (
                                <>
                                  <div className="tiny faint mt-2 mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Certifications mentioned</div>
                                  <div className="row" style={{ gap: 5 }}>{detail.parsed_detail.certifications.map((c: any) => <Badge key={c.name} tone={c.preferred ? "violet" : "indigo"}>{c.name}{c.preferred ? " · preferred" : " · required"}</Badge>)}</div>
                                </>
                              )}
                            </div>
                            <div>
                              <div className="tiny faint mb-1" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Responsibilities</div>
                              <div className="bullet-list">
                                {(detail.parsed_detail?.responsibilities || []).slice(0, 8).map((r: string, i: number) => <div className="bullet-item small" key={i}><span className="bullet-dot" /><span>{r}</span></div>)}
                                {(detail.parsed_detail?.responsibilities || []).length === 0 && <span className="muted small">No responsibilities section was identified.</span>}
                              </div>
                            </div>
                          </div>
                          <details className="mt-3">
                            <summary className="btn-link small" style={{ cursor: "pointer" }}>Show extracted requirements & preferences</summary>
                            <div className="grid grid-2 mt-2" style={{ gap: 14 }}>
                              <div className="stack-sm">
                                <div className="tiny faint" style={{ fontWeight: 700 }}>Required qualifications</div>
                                {(detail.parsed_detail?.required_qualifications || []).map((q: string, i: number) => <div key={i} className="small evidence-box">{q}</div>)}
                              </div>
                              <div className="stack-sm">
                                <div className="tiny faint" style={{ fontWeight: 700 }}>Preferred qualifications</div>
                                {(detail.parsed_detail?.preferred_qualifications || []).map((q: string, i: number) => <div key={i} className="small evidence-box">{q}</div>)}
                              </div>
                            </div>
                          </details>
                          <details className="mt-3">
                            <summary className="btn-link small" style={{ cursor: "pointer" }}>Show original job description ({detail.description?.length || 0} characters)</summary>
                            <div className="pre-wrap small muted mt-2" style={{ background: PALETTE.surfaceTint, border: "1px solid var(--border)", borderRadius: 12, padding: 14, maxHeight: 360, overflow: "auto" }}>{detail.description}</div>
                          </details>
                        </Card>

                        <Card>
                          <div className="row-top" style={{ gap: 12 }}>
                            <div className="stat-icon tone-indigo" style={{ width: 38, height: 38, borderRadius: 12 }}><Sparkles /></div>
                            <div className="grow">
                              <div className="strong">What to do with this report</div>
                              <p className="muted small mt-1">Gaps are information, not rejection. Use <Link to="/planner" className="btn-link">Career Transition Planner</Link> to build a plan for missing essential skills, approve overlooked evidence in <Link to="/discovery" className="btn-link">Experience Discovery</Link>, then generate grounded, reviewable edits for this specific job in Resume Studio. Never add a skill you do not genuinely have.</p>
                              <div className="row mt-2">
                                <Button variant="primary" size="sm" onClick={() => navigate(`/studio?target=job&job=${detail.id}`)}><Sparkles /> Tailor my resume for this job</Button>
                                <Link to="/gaps"><Button size="sm"><ListChecks /> Analyse skills gaps</Button></Link>
                              </div>
                            </div>
                          </div>
                        </Card>
                      </>
                    )}
                  </>
                )}
              </div>
            </div>
          )}
        </>
      )}

      <Modal
        open={deleteOpen}
        title="Delete this job?"
        onClose={() => !deleting && setDeleteOpen(false)}
        footer={
          <>
            <Button onClick={() => setDeleteOpen(false)} disabled={deleting}>Cancel</Button>
            <Button variant="danger" onClick={deleteJob} loading={deleting}><Trash2 /> Delete job</Button>
          </>
        }
      >
        <p className="small">Delete <strong>{detail?.title}</strong> at {detail?.employer} and its match history? This cannot be undone.</p>
      </Modal>
    </div>
  );
}
