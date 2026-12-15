import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Award,
  BadgeCheck,
  BriefcaseBusiness,
  CheckCircle2,
  ChevronDown,
  CircleAlert,
  ClipboardList,
  Download,
  FileText,
  FileUp,
  FolderGit2,
  GraduationCap,
  Info,
  Layers,
  Quote,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Star,
  Trash2,
  UploadCloud,
  Wrench,
} from "lucide-react";
import { api, errorMessage } from "../api";
import { Badge, Button, Callout, Card, CardHead, EmptyState, ErrorBanner, Field, Loading, Modal, ProgressBar, ScoreRing, Tabs, toneForScore, useToast, type Tone } from "../ui";
import { formatDate, timeAgo } from "../format";
import { PALETTE } from "../theme";

type TabId = "overview" | "experience" | "skills" | "education" | "quality" | "evidence";

const SOURCE_LABELS: Record<string, string> = { upload: "Uploaded", generated: "Studio revision", profile: "Built from profile" };

function VerifyBadge({ status, confidence }: { status?: string; confidence?: number }) {
  const s = status || "explicit";
  const map: Record<string, { tone: Tone; label: string }> = {
    explicit: { tone: "green", label: "Explicit" },
    inferred: { tone: "violet", label: "Inferred" },
    needs_confirmation: { tone: "amber", label: "Needs confirmation" },
    missing: { tone: "neutral", label: "Missing" },
  };
  const m = map[s] || { tone: "neutral" as Tone, label: s };
  return (
    <Badge tone={m.tone} title={confidence != null ? `Confidence ${Math.round(confidence * 100)}%` : undefined}>
      {m.label}{confidence != null ? ` · ${Math.round(confidence * 100)}%` : ""}
    </Badge>
  );
}

function EvidenceNote({ children, label = "Evidence" }: { children: React.ReactNode; label?: string }) {
  if (!children) return null;
  return (
    <div className="evidence-box" style={{ marginTop: 6 }}>
      <div className="ev-label"><Quote size={11} /> {label}</div>
      <div>{children}</div>
    </div>
  );
}

function ContactRow({ label, field }: { label: string; field: any }) {
  const value = field?.value;
  return (
    <div className="between" style={{ padding: "9px 0", borderBottom: "1px solid var(--border)", alignItems: "flex-start" }}>
      <div className="grow">
        <div className="tiny faint" style={{ textTransform: "uppercase", letterSpacing: ".08em", fontWeight: 700 }}>{label}</div>
        <div className={value ? "strong break" : "muted"} style={{ fontWeight: value ? 600 : 400 }}>{value || "Not detected"}</div>
      </div>
      <VerifyBadge status={field?.verification_status} confidence={value ? field?.confidence : undefined} />
    </div>
  );
}

export default function ResumeIntelligence() {
  const { toast } = useToast();
  const [resumes, setResumes] = useState<any[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [selectedResumeId, setSelectedResumeId] = useState<string | null>(null);
  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(null);
  const [detail, setDetail] = useState<any | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [tab, setTab] = useState<TabId>("overview");
  const [uploadOpen, setUploadOpen] = useState(false);
  const [pendingFile, setPendingFile] = useState<File | null>(null);
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<any | null>(null);
  const [building, setBuilding] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const applySelection = useCallback((list: any[], preferResume?: string | null, preferVersion?: string | null) => {
    if (!list.length) {
      setSelectedResumeId(null);
      setSelectedVersionId(null);
      setDetail(null);
      return;
    }
    const resume = list.find((r) => r.id === preferResume) || list.find((r) => r.is_master) || list[0];
    const versionId = preferVersion && resume.versions?.some((v: any) => v.id === preferVersion) ? preferVersion : resume.active_version_id || resume.versions?.[0]?.id || null;
    setSelectedResumeId(resume.id);
    setSelectedVersionId(versionId);
  }, []);

  const loadResumes = useCallback(
    async (preferResume?: string | null, preferVersion?: string | null) => {
      setListLoading(true);
      setListError(null);
      try {
        const res = await api.get("/resumes");
        setResumes(res.resumes || []);
        applySelection(res.resumes || [], preferResume ?? selectedResumeId, preferVersion ?? null);
      } catch (err) {
        setListError(errorMessage(err));
      } finally {
        setListLoading(false);
      }
    },
    [applySelection, selectedResumeId]
  );

  useEffect(() => {
    loadResumes();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!selectedResumeId || !selectedVersionId) return;
    let cancelled = false;
    setDetailLoading(true);
    setDetailError(null);
    api
      .get(`/resumes/${selectedResumeId}/versions/${selectedVersionId}`)
      .then((res) => {
        if (!cancelled) setDetail(res);
      })
      .catch((err) => {
        if (!cancelled) setDetailError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedResumeId, selectedVersionId]);

  const selectedResume = useMemo(() => resumes.find((r) => r.id === selectedResumeId) || null, [resumes, selectedResumeId]);

  const selectResume = (resume: any) => {
    setSelectedResumeId(resume.id);
    setSelectedVersionId(resume.active_version_id || resume.versions?.[0]?.id || null);
    setTab("overview");
  };

  const selectVersion = (resumeId: string, versionId: string) => {
    setSelectedResumeId(resumeId);
    setSelectedVersionId(versionId);
  };

  /* ----------------------------- upload ----------------------------- */
  const openUpload = () => {
    setPendingFile(null);
    setUploadTitle("");
    setUploadError(null);
    setUploadOpen(true);
  };

  const acceptFile = (file: File | null) => {
    if (!file) return;
    const ext = file.name.toLowerCase().split(".").pop() || "";
    if (!["pdf", "docx", "txt"].includes(ext)) {
      setUploadError("Unsupported file type. Upload a PDF, DOCX or TXT resume.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setUploadError("The file is larger than the 10 MB upload limit.");
      return;
    }
    setUploadError(null);
    setPendingFile(file);
    if (!uploadTitle) setUploadTitle(file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " "));
  };

  const submitUpload = async () => {
    if (!pendingFile) return;
    setUploading(true);
    setUploadError(null);
    try {
      const form = new FormData();
      form.append("file", pendingFile);
      if (uploadTitle.trim()) form.append("title", uploadTitle.trim());
      const res = await api.upload("/resumes/upload", form);
      toast(`"${res.title}" analyzed — quality score ${res.versions[0]?.quality_score ?? "—"}.`, "success");
      setUploadOpen(false);
      setPendingFile(null);
      setTab("overview");
      await loadResumes(res.id, res.active_version_id);
    } catch (err) {
      setUploadError(errorMessage(err));
    } finally {
      setUploading(false);
    }
  };

  const buildFromProfile = async () => {
    setBuilding(true);
    try {
      const res = await api.post("/resumes/from-profile", {});
      toast(`"${res.title}" created from your profile and verified evidence.`, "success");
      setTab("overview");
      await loadResumes(res.id, res.active_version_id);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBuilding(false);
    }
  };

  /* ----------------------------- actions ----------------------------- */
  const setMaster = async (resume: any) => {
    setBusyAction(`master-${resume.id}`);
    try {
      await api.post(`/resumes/${resume.id}/master`);
      toast(`"${resume.title}" is now your master resume. Evidence bank synced.`, "success");
      await loadResumes(resume.id, resume.active_version_id);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusyAction(null);
    }
  };

  const activateVersion = async (resumeId: string, versionId: string) => {
    setBusyAction(`activate-${versionId}`);
    try {
      await api.post(`/resumes/${resumeId}/versions/${versionId}/activate`);
      toast("Active version updated.", "success");
      await loadResumes(resumeId, versionId);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusyAction(null);
    }
  };

  const exportVersion = async (resumeId: string, versionId: string, format: "docx" | "pdf") => {
    setBusyAction(`export-${versionId}-${format}`);
    try {
      const filename = await api.download(`/resumes/${resumeId}/versions/${versionId}/export?format=${format}`, `Resume.${format}`);
      toast(`Exported ${filename}`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusyAction(null);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setBusyAction(`delete-${deleteTarget.id}`);
    try {
      await api.del(`/resumes/${deleteTarget.id}`);
      toast(`Deleted "${deleteTarget.title}" and its files.`, "success");
      setDeleteTarget(null);
      setDetail(null);
      await loadResumes(null, null);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusyAction(null);
    }
  };

  const refreshAll = async () => {
    if (selectedResumeId) await loadResumes(selectedResumeId, selectedVersionId);
    else await loadResumes();
    if (selectedResumeId && selectedVersionId) {
      try {
        setDetail(await api.get(`/resumes/${selectedResumeId}/versions/${selectedVersionId}`));
      } catch {
        /* ignore */
      }
    }
  };

  /* ----------------------------- render ----------------------------- */
  const tabs: Array<{ id: TabId; label: string; icon: React.ReactNode; count?: number }> = [
    { id: "overview", label: "Overview", icon: <FileText /> },
    { id: "experience", label: "Experience", icon: <BriefcaseBusiness />, count: detail?.extracted?.experience?.length ?? 0 },
    { id: "skills", label: "Skills & Tools", icon: <Wrench />, count: (detail?.extracted?.skills?.length ?? 0) + (detail?.extracted?.tools?.length ?? 0) },
    { id: "education", label: "Education & Credentials", icon: <GraduationCap />, count: (detail?.extracted?.education?.length ?? 0) + (detail?.extracted?.certifications?.length ?? 0) + (detail?.extracted?.projects?.length ?? 0) },
    { id: "quality", label: "Quality Report", icon: <Star /> },
    { id: "evidence", label: "Evidence & Provenance", icon: <ShieldCheck /> },
  ];

  return (
    <div className="stack-lg">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="page-eyebrow"><FileText size={13} /> Resume Intelligence</div>
          <h1 className="page-title">Understand your resume, claim by claim</h1>
          <p className="page-sub">Upload PDF, DOCX or TXT resumes. Futurionyx extracts structured evidence — every item keeps its source excerpt, verification status and confidence. Nothing is invented, and your original file is never modified.</p>
        </div>
        <div className="page-actions">
          <Button onClick={buildFromProfile} loading={building}><Sparkles /> Build from profile</Button>
          <Button variant="primary" onClick={openUpload}><FileUp /> Upload resume</Button>
        </div>
      </div>

      {listError && <ErrorBanner message={listError} onRetry={() => loadResumes()} />}

      {listLoading && resumes.length === 0 ? (
        <Loading label="Loading your resumes…" />
      ) : resumes.length === 0 ? (
        <div className="grid grid-2-1">
          <Card>
            <div className="dropzone" onClick={openUpload} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && openUpload()}>
              <div className="dropzone-icon"><UploadCloud /></div>
              <h3 style={{ fontSize: 18 }}>Upload your resume to begin</h3>
              <p className="muted small mt-1" style={{ maxWidth: 460, margin: "6px auto 0" }}>Drag and drop a PDF, DOCX or TXT file here, or click to choose one. Maximum 10 MB. Scanned image-only PDFs cannot be read — export a text-based PDF or upload DOCX/TXT.</p>
              <div className="row mt-3" style={{ justifyContent: "center" }}><Button variant="primary"><UploadCloud /> Choose file</Button></div>
            </div>
            <div className="grid grid-3 mt-3" style={{ gap: 12 }}>
              {[
                { icon: <ShieldCheck />, title: "Evidence-tagged", text: "Every extracted claim links to its source section and excerpt." },
                { icon: <Layers />, title: "Explicit vs inferred", text: "Skills inferred from experience are separated until you confirm them." },
                { icon: <Star />, title: "Quality, not ATS", text: "A transparent nine-dimension score — not an ATS score or a hiring guarantee." },
              ].map((f) => (
                <div key={f.title} className="evidence-box">
                  <div className="row" style={{ gap: 7, marginBottom: 4, color: PALETTE.indigo600 }}>{f.icon}<span className="strong small">{f.title}</span></div>
                  <div className="small muted">{f.text}</div>
                </div>
              ))}
            </div>
          </Card>
          <Card>
            <CardHead title="No resume yet?" sub="No file handy? Build a structured resume from your profile." icon={<Sparkles size={17} color={PALETTE.indigo600} />} />
            <p className="muted small">Complete <Link to="/profile" className="btn-link">My Profile</Link> with your experience and skills, then generate a master resume here. You can also approve experience through <Link to="/discovery" className="btn-link">Experience Discovery</Link> first — approved items become reusable evidence.</p>
            <div className="mt-3"><Button onClick={buildFromProfile} loading={building}><Sparkles /> Build from profile</Button></div>
          </Card>
        </div>
      ) : (
        <div className="grid grid-1-2" style={{ alignItems: "start" }}>
          {/* Left: resumes + versions */}
          <div className="stack-lg">
            <Card>
              <CardHead title="Resumes" sub={`${resumes.length} document${resumes.length > 1 ? "s" : ""} · master drives analysis`} actions={<Button size="sm" onClick={openUpload}><FileUp /> Upload</Button>} />
              <div className="stack-sm">
                {resumes.map((r) => {
                  const active = r.id === selectedResumeId;
                  return (
                    <div key={r.id} className={`resume-card ${active ? "active" : ""}`} onClick={() => selectResume(r)} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && selectResume(r)}>
                      <div className="between" style={{ alignItems: "flex-start" }}>
                        <div className="grow">
                          <div className="row" style={{ gap: 6 }}>
                            <span className="strong" style={{ fontSize: 14.2 }}>{r.title}</span>
                            {r.is_master && <Badge tone="indigo"><Star size={11} /> Master</Badge>}
                          </div>
                          <div className="muted tiny mt-1">{r.version_count} version{r.version_count > 1 ? "s" : ""} · updated {timeAgo(r.updated_at)}</div>
                        </div>
                        <ScoreRing score={r.latest_quality_score} size={48} stroke={5} />
                      </div>
                      <div className="row mt-2" style={{ gap: 6 }}>
                        <Badge tone="neutral">{r.active_version?.source ? SOURCE_LABELS[r.active_version.source] || r.active_version.source : "Version"}</Badge>
                        {r.active_version?.original_filename && <span className="tiny faint break">{r.active_version.original_filename}</span>}
                      </div>
                      {active && (
                        <>
                          <div className="row mt-2" onClick={(e) => e.stopPropagation()} style={{ gap: 6 }}>
                            {!r.is_master && (
                              <Button size="sm" onClick={() => setMaster(r)} loading={busyAction === `master-${r.id}`}><Star /> Set as master</Button>
                            )}
                            <Button size="sm" variant="danger" onClick={() => setDeleteTarget(r)}><Trash2 /> Delete</Button>
                          </div>
                          <div className="stack-sm mt-2" onClick={(e) => e.stopPropagation()}>
                            {r.versions?.map((v: any) => {
                              const vActive = v.id === r.active_version_id;
                              const vSelected = v.id === selectedVersionId && r.id === selectedResumeId;
                              return (
                                <div key={v.id} style={{ border: `1px solid ${vSelected ? PALETTE.indigo300 : "var(--border)"}`, background: vSelected ? PALETTE.indigo50 : PALETTE.surface, borderRadius: 12, padding: "9px 10px" }}>
                                  <div className="between" style={{ alignItems: "flex-start" }}>
                                    <div className="grow" style={{ cursor: "pointer" }} onClick={() => selectVersion(r.id, v.id)}>
                                      <div className="row" style={{ gap: 6 }}>
                                        <span className="strong small">v{v.version_number}</span>
                                        <span className="small break" style={{ fontWeight: 550 }}>{v.label}</span>
                                        {vActive && <Badge tone="green">Active</Badge>}
                                      </div>
                                      <div className="tiny faint mt-1">{SOURCE_LABELS[v.source] || v.source} · {formatDate(v.created_at)} · quality {v.quality_score ?? "—"} ({v.quality_grade || "—"})</div>
                                    </div>
                                    <div className="row" style={{ gap: 4 }}>
                                      {!vActive && (
                                        <Button size="sm" variant="ghost" onClick={() => activateVersion(r.id, v.id)} loading={busyAction === `activate-${v.id}`} title="Make this the active version"><CheckCircle2 /> Activate</Button>
                                      )}
                                      <Button size="sm" variant="ghost" onClick={() => exportVersion(r.id, v.id, "docx")} loading={busyAction === `export-${v.id}-docx`} title="Export DOCX"><Download /> DOCX</Button>
                                      <Button size="sm" variant="ghost" onClick={() => exportVersion(r.id, v.id, "pdf")} loading={busyAction === `export-${v.id}-pdf`} title="Export PDF"><Download /> PDF</Button>
                                    </div>
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        </>
                      )}
                    </div>
                  );
                })}
              </div>
            </Card>

            <Card>
              <CardHead title="Evidence classifications" sub="How to read statuses across this page" icon={<Info size={16} color={PALETTE.indigo600} />} />
              <div className="stack-sm small">
                <div className="row" style={{ alignItems: "flex-start" }}><Badge tone="green">Explicit</Badge><span className="muted grow">Stated directly in your resume (listed skill, bullet, degree). Verbatim excerpt preserved.</span></div>
                <div className="row" style={{ alignItems: "flex-start" }}><Badge tone="violet">Inferred</Badge><span className="muted grow">Derived from your resume text by the skills taxonomy. Not treated as a confirmed claim until you approve it.</span></div>
                <div className="row" style={{ alignItems: "flex-start" }}><Badge tone="amber">Needs confirmation</Badge><span className="muted grow">The parser could not fully structure this item (e.g. missing dates or employer). Review before relying on it.</span></div>
                <div className="row" style={{ alignItems: "flex-start" }}><Badge tone="neutral">Missing</Badge><span className="muted grow">A standard section or contact field was not detected. Nothing is filled in for you.</span></div>
              </div>
            </Card>
          </div>

          {/* Right: version detail */}
          <div className="stack-lg" style={{ minWidth: 0 }}>
            {detailError && <ErrorBanner message={detailError} onRetry={() => setSelectedVersionId((v) => v)} />}
            {detailLoading && !detail ? (
              <Card><Loading label="Loading version details…" /></Card>
            ) : !detail || detailError ? null : (
              <>
                <Card>
                  <div className="between" style={{ alignItems: "flex-start" }}>
                    <div className="grow">
                      <div className="row" style={{ gap: 7 }}>
                        <span className="tiny faint" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>{detail.resume_title} · v{detail.version_number}</span>
                        {detail.is_active && <Badge tone="green">Active version</Badge>}
                        {detail.is_master_resume && <Badge tone="indigo">Master resume</Badge>}
                      </div>
                      <h2 style={{ fontSize: 20, marginTop: 5 }}>{detail.label}</h2>
                      <div className="muted small mt-1">
                        {SOURCE_LABELS[detail.source] || detail.source} · created {formatDate(detail.created_at)}
                        {detail.original_filename ? ` · ${detail.original_filename}` : ""}
                        {detail.base_version_id ? " · derived from an earlier version (original preserved)" : ""}
                      </div>
                    </div>
                    <div className="row">
                      <Button size="sm" variant="ghost" onClick={refreshAll}><RefreshCw /> Refresh</Button>
                      <Button size="sm" onClick={() => exportVersion(detail.resume_id, detail.id, "docx")} loading={busyAction === `export-${detail.id}-docx`}><Download /> DOCX</Button>
                      <Button size="sm" onClick={() => exportVersion(detail.resume_id, detail.id, "pdf")} loading={busyAction === `export-${detail.id}-pdf`}><Download /> PDF</Button>
                    </div>
                  </div>
                  <div className="row mt-3" style={{ gap: 18 }}>
                    <div className="row" style={{ gap: 10 }}>
                      <ScoreRing score={detail.quality?.score} size={64} stroke={7} label={detail.quality?.grade} />
                      <div>
                        <div className="tiny faint" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Resume quality</div>
                        <div className="strong">{detail.quality?.grade_label || "—"}</div>
                      </div>
                    </div>
                    <span className="pill"><BriefcaseBusiness size={14} /> {detail.stats?.role_count ?? 0} role(s)</span>
                    <span className="pill"><ClipboardList size={14} /> {detail.stats?.bullet_count ?? 0} bullets · {detail.stats?.quantified_bullet_count ?? 0} quantified</span>
                    <span className="pill"><Star size={14} /> {detail.stats?.total_experience_years ?? "—"} yrs evidenced</span>
                    <span className="pill"><Wrench size={14} /> {detail.stats?.explicit_skill_count ?? 0} listed · {detail.stats?.inferred_skill_count ?? 0} inferred</span>
                  </div>
                </Card>

                <Tabs tabs={tabs} active={tab} onChange={setTab} />

                {tab === "overview" && <OverviewTab detail={detail} />}
                {tab === "experience" && <ExperienceTab detail={detail} />}
                {tab === "skills" && <SkillsTab detail={detail} />}
                {tab === "education" && <EducationTab detail={detail} />}
                {tab === "quality" && <QualityTab detail={detail} />}
                {tab === "evidence" && <EvidenceTab detail={detail} />}
              </>
            )}
          </div>
        </div>
      )}

      {/* Upload modal */}
      <Modal
        open={uploadOpen}
        title="Upload a resume"
        onClose={() => !uploading && setUploadOpen(false)}
        footer={
          <>
            <Button onClick={() => setUploadOpen(false)} disabled={uploading}>Cancel</Button>
            <Button variant="primary" onClick={submitUpload} loading={uploading} disabled={!pendingFile}>{pendingFile ? "Analyze resume" : "Choose a file first"}</Button>
          </>
        }
      >
        <div className="stack">
          <div
            className={`dropzone ${dragOver ? "drag" : ""}`}
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => { e.preventDefault(); setDragOver(false); acceptFile(e.dataTransfer.files?.[0] || null); }}
            role="button"
            tabIndex={0}
          >
            <div className="dropzone-icon"><UploadCloud /></div>
            {pendingFile ? (
              <>
                <div className="strong">{pendingFile.name}</div>
                <div className="muted small mt-1">{(pendingFile.size / 1024).toFixed(0)} KB · click or drop to replace</div>
              </>
            ) : (
              <>
                <div className="strong">Drag and drop your resume here</div>
                <div className="muted small mt-1">or click to browse · PDF, DOCX or TXT · up to 10 MB</div>
              </>
            )}
            <input ref={fileInputRef} type="file" accept=".pdf,.docx,.txt" style={{ display: "none" }} onChange={(e) => acceptFile(e.target.files?.[0] || null)} />
          </div>
          <Field label="Resume title" optional hint="A short name to recognise this document, e.g. 'Master Resume' or 'Nursing CV 2026'.">
            <input className="input" value={uploadTitle} onChange={(e) => setUploadTitle(e.target.value)} placeholder="My Resume" maxLength={120} />
          </Field>
          {uploadError && <ErrorBanner message={uploadError} />}
          <Callout kind="neutral">
            Your file is parsed on this machine. The first resume you upload becomes your master resume; additional uploads are stored separately for comparison and targeting.
          </Callout>
        </div>
      </Modal>

      {/* Delete confirmation */}
      <Modal
        open={!!deleteTarget}
        title="Delete this resume?"
        onClose={() => !busyAction && setDeleteTarget(null)}
        footer={
          <>
            <Button onClick={() => setDeleteTarget(null)} disabled={!!busyAction}>Cancel</Button>
            <Button variant="danger" onClick={confirmDelete} loading={busyAction === `delete-${deleteTarget?.id}`}><Trash2 /> Delete permanently</Button>
          </>
        }
      >
        <p className="small">
          This permanently deletes <strong>{deleteTarget?.title}</strong>, all of its versions {deleteTarget?.version_count > 1 ? `(${deleteTarget.version_count}) ` : ""}and uploaded file. Quality reports and Studio change sets for this resume are removed too. This cannot be undone.
        </p>
        {deleteTarget?.is_master && resumes.length > 1 && <Callout kind="warn">Another resume will be promoted to master automatically and the evidence bank will resync to it.</Callout>}
      </Modal>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Tabs                                                                */
/* ------------------------------------------------------------------ */
function OverviewTab({ detail }: { detail: any }) {
  const ex = detail.extracted || {};
  const contact = ex.contact || {};
  const stats = ex.stats || {};
  const summary = ex.summary;
  return (
    <div className="stack-lg">
      <div className="grid grid-4" style={{ gap: 12 }}>
        {[
          { label: "Roles parsed", value: stats.role_count ?? 0, icon: <BriefcaseBusiness />, tone: "tone-indigo" },
          { label: "Bullets · quantified", value: `${stats.bullet_count ?? 0} · ${stats.quantified_bullet_count ?? 0}`, icon: <ClipboardList />, tone: "tone-teal" },
          { label: "Experience evidenced", value: `${stats.total_experience_years ?? "—"} yrs`, icon: <Star />, tone: "tone-violet" },
          { label: "Education · certs", value: `${stats.education_count ?? 0} · ${stats.certification_count ?? 0}`, icon: <GraduationCap />, tone: "tone-amber" },
        ].map((s) => (
          <Card key={s.label} pad={false} className="stat-tile" style={{ padding: "13px 14px" }}>
            <div className={`stat-icon ${s.tone}`} style={{ width: 36, height: 36, borderRadius: 11 }}>{s.icon}</div>
            <div>
              <div className="stat-value" style={{ fontSize: 18 }}>{s.value}</div>
              <div className="stat-label" style={{ fontSize: 11.6 }}>{s.label}</div>
            </div>
          </Card>
        ))}
      </div>

      <div className="grid grid-2">
        <Card>
          <CardHead title="Contact & header" sub="Detected from the top of your resume." icon={<BadgeCheck size={16} color={PALETTE.teal} />} />
          <ContactRow label="Name" field={contact.name} />
          <ContactRow label="Email" field={contact.email} />
          <ContactRow label="Phone" field={contact.phone} />
          <ContactRow label="Location" field={contact.location} />
          <ContactRow label="LinkedIn" field={contact.linkedin} />
          {contact.websites?.length > 0 && (
            <div style={{ paddingTop: 9 }}>
              <div className="tiny faint mb-1" style={{ textTransform: "uppercase", letterSpacing: ".08em", fontWeight: 700 }}>Websites</div>
              <div className="row">{contact.websites.map((w: string) => <span className="chip break" key={w}>{w}</span>)}</div>
            </div>
          )}
        </Card>

        <Card>
          <CardHead title="Professional summary" sub={summary ? `${summary.word_count} words · source: ${summary.source_section}` : "No summary detected"} icon={<FileText size={16} color={PALETTE.indigo600} />} actions={summary && <VerifyBadge status={summary.verification_status} confidence={summary.confidence} />} />
          {summary ? (
            <>
              <p style={{ fontSize: 13.7, lineHeight: 1.65 }}>{summary.text}</p>
              <EvidenceNote label="Source excerpt">{summary.source_excerpt}</EvidenceNote>
            </>
          ) : (
            <Callout kind="warn">No professional summary was found. Add one to improve your resume quality score — or use Resume Studio to draft a grounded version from your experience.</Callout>
          )}
        </Card>
      </div>

      {(ex.missing_sections?.length > 0 || ex.extraction_notes?.length > 0) && (
        <Card>
          <CardHead title="Extraction notes & missing information" sub="What Futurionyx could not find — gaps are reported, never filled with invented content." icon={<CircleAlert size={16} color={PALETTE.warning} />} />
          <div className="stack-sm">
            {ex.missing_sections?.length > 0 && (
              <div className="row">
                <span className="small strong">Sections not detected:</span>
                {ex.missing_sections.map((s: string) => <Badge key={s} tone="neutral">{s}</Badge>)}
              </div>
            )}
            {ex.extraction_notes?.map((n: string, i: number) => (
              <div className="callout callout-warn" key={i}><AlertTriangle size={15} /><div>{n}</div></div>
            ))}
          </div>
        </Card>
      )}

      <Card>
        <CardHead title="Extracted raw text" sub={`${detail.raw_text?.length ?? 0} characters extracted from ${detail.original_filename || "the resume"}.`} icon={<FileText size={16} color={PALETTE.textSecondary} />} />
        <details>
          <summary className="btn-link small" style={{ cursor: "pointer" }}>Show extracted text</summary>
          <pre className="pre-wrap small muted" style={{ marginTop: 10, background: PALETTE.surfaceTint, border: "1px solid var(--border)", borderRadius: 12, padding: 14, maxHeight: 420, overflow: "auto", fontFamily: "inherit" }}>{detail.raw_text}</pre>
        </details>
      </Card>
    </div>
  );
}

function ExperienceTab({ detail }: { detail: any }) {
  const roles = detail.extracted?.experience || [];
  if (!roles.length) {
    return (
      <Card>
        <EmptyState icon={<BriefcaseBusiness />} title="No work experience was parsed" description="Use a standard 'Professional Experience' heading with employer, title, dates and bullet points per role, or complete the experience section in your profile and build a resume from it." />
      </Card>
    );
  }
  return (
    <div className="stack-lg">
      {roles.map((role: any, rIdx: number) => {
        const bullets: any[] = role.bullets || [];
        const groups: Array<{ label: string | null; dates?: string; bullets: Array<{ b: any; idx: number }> }> = [];
        bullets.forEach((b, idx) => {
          const key = b.assignment || null;
          let g = groups.find((x) => x.label === key);
          if (!g) {
            const a = (role.assignments || []).find((x: any) => x.label === key);
            g = { label: key, dates: a ? `${a.start_date || ""} – ${a.end_date || ""}` : undefined, bullets: [] };
            groups.push(g);
          }
          g.bullets.push({ b, idx });
        });
        const quantified = bullets.filter((b: any) => b.has_metric).length;
        return (
          <Card key={rIdx}>
            <div className="between" style={{ alignItems: "flex-start" }}>
              <div className="grow">
                <div className="row" style={{ gap: 7 }}>
                  <Badge tone="indigo">Role {rIdx + 1}</Badge>
                  <VerifyBadge status={role.verification_status} confidence={role.confidence} />
                  {role.is_current && <Badge tone="green">Current</Badge>}
                </div>
                <h3 style={{ fontSize: 17.5, marginTop: 7 }}>{role.title || "Title not detected"}</h3>
                <div className="muted" style={{ fontWeight: 550 }}>{role.employer || "Employer not detected"}{role.location ? ` · ${role.location}` : ""}</div>
                <div className="row mt-2" style={{ gap: 7 }}>
                  <span className="pill"><BriefcaseBusiness size={13} /> {role.start_date || "?"} – {role.is_current ? "Present" : role.end_date || "?"}</span>
                  <span className="pill"><ClipboardList size={13} /> {bullets.length} bullets</span>
                  <span className="pill" style={quantified === 0 ? { borderColor: PALETTE.warningBorder, background: PALETTE.warningSoft, color: PALETTE.warningDark } : undefined}><Star size={13} /> {quantified} quantified</span>
                </div>
                {role.context && <div className="small muted mt-2"><strong>Context:</strong> {role.context}</div>}
              </div>
            </div>
            <EvidenceNote label="Role header evidence">{role.source_excerpt}</EvidenceNote>

            {groups.map((g, gi) => (
              <div key={gi} style={{ marginTop: 16 }}>
                {g.label && (
                  <div className="between" style={{ marginBottom: 8 }}>
                    <div className="row" style={{ gap: 8 }}>
                      <span className="strong" style={{ fontSize: 13.6 }}>{g.label}</span>
                      {g.dates && <span className="tiny faint">{g.dates}</span>}
                    </div>
                    <Badge tone="neutral" className="tiny">{g.bullets.length} bullets</Badge>
                  </div>
                )}
                <div className="stack-sm">
                  {g.bullets.map(({ b, idx }) => (
                    <div key={idx} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: "10px 12px", background: PALETTE.surface }}>
                      <div className="row-top">
                        <span className="bullet-dot" style={{ marginTop: 7 }} />
                        <div className="grow">
                          <div style={{ fontSize: 13.5, lineHeight: 1.58 }}>{b.text}</div>
                          <div className="row mt-1" style={{ gap: 6 }}>
                            {b.has_metric ? <Badge tone="green"><Star size={11} /> Measurable: {b.metric_texts?.join(", ")}</Badge> : <Badge tone="neutral">No measurable result detected</Badge>}
                            {b.revised && <Badge tone="violet">Revised in Studio</Badge>}
                          </div>
                          <details style={{ marginTop: 5 }}>
                            <summary className="tiny faint" style={{ cursor: "pointer" }}>Source excerpt</summary>
                            <div className="tiny muted mt-1">{b.source_excerpt}</div>
                          </details>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
            {role.notes?.length > 0 && (
              <div className="mt-3">
                <div className="tiny faint mb-1" style={{ textTransform: "uppercase", letterSpacing: ".08em", fontWeight: 700 }}>Parse notes</div>
                {role.notes.map((n: string, i: number) => <div key={i} className="small muted">• {n}</div>)}
              </div>
            )}
          </Card>
        );
      })}
    </div>
  );
}

function SkillGroup({ title, items, inferred }: { title: string; items: any[]; inferred?: boolean }) {
  const byCategory: Record<string, any[]> = {};
  for (const item of items) {
    const cat = item.category || "Skills";
    (byCategory[cat] ||= []).push(item);
  }
  const categories = Object.keys(byCategory);
  if (!categories.length) return null;
  return (
    <div>
      <div className="row mb-2" style={{ gap: 8 }}>
        <h3 style={{ fontSize: 15.5 }}>{title}</h3>
        <Badge tone={inferred ? "violet" : "green"}>{items.length} {inferred ? "inferred" : "listed"}</Badge>
      </div>
      {inferred && <p className="muted small mb-2">These were detected in your summary, bullets or projects by the skills taxonomy. They are <strong>not</strong> confirmed claims — approve them in the evidence bank or add them to your resume only if accurate.</p>}
      <div className="stack-sm">
        {categories.map((cat) => (
          <div key={cat} className="evidence-box">
            <div className="ev-label">{cat}</div>
            <div className="row" style={{ gap: 6 }}>
              {byCategory[cat].map((s: any, i: number) => (
                <span className="chip" key={`${s.name}-${i}`} title={s.source_excerpt ? `Evidence: ${s.source_excerpt}` : undefined} style={inferred ? { background: PALETTE.violetSoft, borderColor: PALETTE.violetBorder, color: PALETTE.violetDark } : undefined}>
                  {s.name}
                  {s.canonical && s.canonical !== s.name && <span className="tiny faint">→ {s.canonical}</span>}
                </span>
              ))}
            </div>
            {inferred && byCategory[cat][0]?.source_excerpt && <div className="tiny faint mt-1">e.g. “{byCategory[cat][0].source_excerpt}”</div>}
          </div>
        ))}
      </div>
    </div>
  );
}

function SkillsTab({ detail }: { detail: any }) {
  const ex = detail.extracted || {};
  const listed = [...(ex.skills || []), ...(ex.tools || [])].filter((s: any) => s.origin === "listed");
  const inferred = [...(ex.skills || []), ...(ex.tools || [])].filter((s: any) => s.origin !== "listed");
  const listedSkills = listed.filter((s: any) => s.kind !== "tool");
  const listedTools = listed.filter((s: any) => s.kind === "tool");
  const inferredSkills = inferred.filter((s: any) => s.kind !== "tool");
  const inferredTools = inferred.filter((s: any) => s.kind === "tool");
  if (!listed.length && !inferred.length) {
    return <Card><EmptyState icon={<Wrench />} title="No skills detected" description="Add a Skills section listing your tools, technologies and capabilities, grouped by category." /></Card>;
  }
  return (
    <div className="stack-lg">
      <Callout kind="info">
        <strong>{listed.length} explicitly listed</strong> items and <strong>{inferred.length} inferred</strong> items were found. Explicit items are verbatim from your resume's skills sections; inferred items are leads for you to verify.
      </Callout>
      <Card><SkillGroup title="Listed skills" items={listedSkills} /></Card>
      <Card><SkillGroup title="Listed tools, platforms & technologies" items={listedTools} /></Card>
      {(inferredSkills.length > 0 || inferredTools.length > 0) && (
        <Card>
          <SkillGroup title="Inferred from your experience text" items={[...inferredSkills, ...inferredTools]} inferred />
        </Card>
      )}
    </div>
  );
}

function EducationTab({ detail }: { detail: any }) {
  const ex = detail.extracted || {};
  const education = ex.education || [];
  const certs = ex.certifications || [];
  const projects = ex.projects || [];
  const extra = ex.additional_sections || [];
  return (
    <div className="stack-lg">
      <Card>
        <CardHead title="Education" sub={`${education.length} entr${education.length === 1 ? "y" : "ies"} detected`} icon={<GraduationCap size={17} color={PALETTE.indigo500} />} />
        {education.length === 0 ? (
          <Callout kind="warn">No education section was detected. If you have degrees or credentials, add an Education section — otherwise note your equivalent experience.</Callout>
        ) : (
          <div className="stack-sm">
            {education.map((e: any, i: number) => (
              <div key={i} className="evidence-box" style={{ background: PALETTE.surface }}>
                <div className="between" style={{ alignItems: "flex-start" }}>
                  <div className="grow">
                    <div className="strong">{e.degree || "Degree not detected"}</div>
                    <div className="muted small">{e.institution || "Institution not detected"}{e.location ? ` · ${e.location}` : ""}{e.year ? ` · ${e.year}` : ""}</div>
                  </div>
                  <VerifyBadge status={e.verification_status} confidence={e.confidence} />
                </div>
                {e.source_excerpt && <EvidenceNote label="Source excerpt">{e.source_excerpt}</EvidenceNote>}
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card>
        <CardHead title="Certifications & licenses" sub={`${certs.length} detected`} icon={<Award size={17} color={PALETTE.teal} />} />
        {certs.length === 0 ? (
          <Callout kind="info">No certifications or licenses were detected in this version. Relevant credentials (or a note that none are required for your target) can strengthen your profile.</Callout>
        ) : (
          <div className="stack-sm">
            {certs.map((c: any, i: number) => (
              <div key={i} className="evidence-box" style={{ background: PALETTE.surface }}>
                <div className="between" style={{ alignItems: "flex-start" }}>
                  <div className="grow">
                    <div className="strong">{c.name}</div>
                    <div className="muted small">{c.issuer || "Issuer not specified"}{c.year ? ` · ${c.year}` : ""}</div>
                  </div>
                  <VerifyBadge status={c.verification_status} confidence={c.confidence} />
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card>
        <CardHead title="Projects" sub={`${projects.length} detected`} icon={<FolderGit2 size={17} color={PALETTE.warning} />} />
        {projects.length === 0 ? (
          <Callout kind="info">No projects section was detected. Projects are optional but can be valuable evidence when changing industries.</Callout>
        ) : (
          <div className="stack-sm">
            {projects.map((p: any, i: number) => (
              <div key={i} className="evidence-box" style={{ background: PALETTE.surface }}>
                <div className="strong">{p.name}</div>
                {p.description && <div className="small muted">{p.description}</div>}
                <div className="bullet-list mt-2">
                  {(p.bullets || []).map((b: any, j: number) => (
                    <div className="bullet-item" key={j}><span className="bullet-dot" /><span>{b.text} {b.has_metric && <Badge tone="green">Measured</Badge>}</span></div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {extra.length > 0 && (
        <Card>
          <CardHead title="Additional sections" sub="Preserved from your resume as written." icon={<Layers size={17} color={PALETTE.textSecondary} />} />
          <div className="stack-sm">
            {extra.map((s: any, i: number) => (
              <div key={i} className="evidence-box" style={{ background: PALETTE.surface }}>
                <div className="ev-label">{s.heading}</div>
                <div className="pre-wrap small">{s.text}</div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

function QualityTab({ detail }: { detail: any }) {
  const q = detail.quality || {};
  const dims = q.dimensions || [];
  if (!dims.length) return <Card><EmptyState icon={<Star />} title="No quality report available" /></Card>;
  return (
    <div className="stack-lg">
      <Card>
        <div className="row" style={{ gap: 22, alignItems: "center" }}>
          <ScoreRing score={q.score} size={132} stroke={11} label={q.grade} />
          <div className="grow">
            <div className="page-eyebrow" style={{ marginBottom: 4 }}><Star size={13} /> Futurionyx Resume Quality Score</div>
            <h2 style={{ fontSize: 22 }}>{q.score} / 100 · {q.grade} — {q.grade_label}</h2>
            <p className="muted mt-1">{q.verdict}</p>
            <div className="row mt-2" style={{ gap: 7 }}>
              <Badge tone="indigo">{dims.length} dimensions</Badge>
              <Badge tone="neutral">Deterministic heuristics</Badge>
              <Badge tone="neutral">Verified {formatDate(q.analyzed_at)}</Badge>
            </div>
          </div>
        </div>
        <div className="callout callout-neutral mt-3"><Info size={15} /><div>{q.disclaimer}</div></div>
      </Card>

      <div className="grid grid-2-1">
        <Card>
          <CardHead title="Dimension breakdown" sub={q.methodology} icon={<Layers size={17} color={PALETTE.indigo600} />} />
          <div className="stack-sm">
            {dims.map((dim: any) => {
              const tone = dim.percent >= 80 ? "green" : dim.percent >= 60 ? "teal" : dim.percent >= 40 ? "amber" : "rose";
              return (
                <div className="dimension-bar" key={dim.key}>
                  <div className="between" style={{ marginBottom: 5 }}>
                    <div>
                      <span className="strong" style={{ fontSize: 13.8 }}>{dim.label}</span>
                      <span className="muted small" style={{ marginLeft: 8 }}>{dim.score} / {dim.max_score}</span>
                    </div>
                    <Badge tone={tone}>{Math.round(dim.percent)}%</Badge>
                  </div>
                  <ProgressBar value={dim.percent} tone={tone} />
                  <div className="muted small mt-1">{dim.summary}</div>
                  <div className="stack-sm mt-2" style={{ gap: 6 }}>
                    {(dim.findings || []).map((f: any, i: number) => (
                      <div key={i} className={`callout callout-${f.severity === "critical" ? "danger" : f.severity === "warning" ? "warn" : f.severity === "strength" ? "success" : "neutral"}`}>
                        {f.severity === "strength" ? <CheckCircle2 size={15} /> : f.severity === "info" ? <Info size={15} /> : <AlertTriangle size={15} />}
                        <div>
                          <div className="strong">{f.message}</div>
                          {f.severity !== "strength" && <div className="mt-1">{f.recommendation}</div>}
                          {f.evidence && <div className="tiny faint mt-1">Example: “{f.evidence}”</div>}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>

        <div className="stack-lg">
          <Card>
            <CardHead title="Priority actions" sub="Largest score gains first" icon={<Sparkles size={17} color={PALETTE.warning} />} />
            {(q.priority_actions || []).length === 0 ? (
              <div className="callout callout-success"><CheckCircle2 size={15} /><div>No major issues found — this resume is in excellent shape. Keep tailoring it per role in Resume Studio.</div></div>
            ) : (
              <div className="stack-sm">
                {q.priority_actions.map((a: any, i: number) => (
                  <div key={i} className="evidence-box">
                    <div className="row" style={{ gap: 6, marginBottom: 3 }}>
                      <Badge tone={a.severity === "critical" ? "rose" : a.severity === "warning" ? "amber" : "neutral"}>{a.severity}</Badge>
                      <span className="tiny faint">{a.dimension_label}</span>
                    </div>
                    <div className="strong small">{a.issue}</div>
                    <div className="small muted mt-1">{a.action}</div>
                  </div>
                ))}
              </div>
            )}
          </Card>
          {(q.strengths || []).length > 0 && (
            <Card>
              <CardHead title="Strengths" sub="Keep doing these" icon={<BadgeCheck size={17} color={PALETTE.teal} />} />
              <div className="stack-sm">
                {q.strengths.map((s: string, i: number) => (
                  <div className="row-top" key={i}><CheckCircle2 size={15} color={PALETTE.teal} style={{ marginTop: 2, flex: "none" }} /><span className="small">{s}</span></div>
                ))}
              </div>
            </Card>
          )}
          <Card>
            <CardHead title="Turn findings into edits" icon={<Sparkles size={17} color={PALETTE.indigo600} />} />
            <p className="muted small">Resume Studio can generate grounded, reviewable improvements for a target role — and it never invents metrics to close the measurable-impact gap.</p>
            <Link to="/studio" className="mt-2" style={{ display: "inline-block" }}><Button variant="primary" size="sm"><Sparkles /> Open Resume Studio</Button></Link>
          </Card>
        </div>
      </div>
    </div>
  );
}

function EvidenceTab({ detail }: { detail: any }) {
  const ex = detail.extracted || {};
  const stats = ex.stats || {};
  const explicit = stats.explicit_skill_count ?? 0;
  const inferred = stats.inferred_skill_count ?? 0;
  const roles = ex.experience || [];
  const needs = roles.filter((r: any) => r.verification_status === "needs_confirmation").length;
  const missing = ex.missing_sections || [];
  return (
    <div className="stack-lg">
      <Card>
        <CardHead title="Evidence coverage of this resume" sub="How each extracted element is classified. The evidence bank mirrors the active master version and adds your approved discovery evidence." icon={<ShieldCheck size={17} color={PALETTE.teal} />} />
        <div className="grid grid-4" style={{ gap: 12 }}>
          {[
            { label: "Explicit skills & tools", value: explicit, tone: "tone-green", icon: <CheckCircle2 /> },
            { label: "Inferred skills (unconfirmed)", value: inferred, tone: "tone-violet", icon: <Sparkles /> },
            { label: "Roles needing confirmation", value: needs, tone: needs ? "tone-amber" : "tone-slate", icon: <CircleAlert /> },
            { label: "Missing sections", value: missing.length, tone: "tone-slate", icon: <Layers /> },
          ].map((s) => (
            <div key={s.label} className="evidence-box row" style={{ alignItems: "center", gap: 11 }}>
              <div className={`stat-icon ${s.tone}`} style={{ width: 36, height: 36, borderRadius: 11 }}>{s.icon}</div>
              <div>
                <div className="strong" style={{ fontSize: 19, fontFamily: "var(--font-display)" }}>{s.value}</div>
                <div className="tiny muted">{s.label}</div>
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <CardHead title="Where every extracted item comes from" sub="Each record stores its source section, verbatim excerpt, verification status and confidence." />
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Extraction category</th><th>Count</th><th>Verification status</th><th>Source</th></tr></thead>
            <tbody>
              {[
                { cat: "Contact fields", count: 5, status: "Explicit or missing", src: "Resume header" },
                { cat: "Professional summary", count: ex.summary ? 1 : 0, status: ex.summary ? "Explicit" : "Missing", src: "Summary section" },
                { cat: "Skills & tools (listed)", count: explicit, status: "Explicit", src: "Skills sections (verbatim)" },
                { cat: "Skills & tools (inferred)", count: inferred, status: "Inferred — needs your confirmation", src: "Summary, experience, projects" },
                { cat: "Work roles", count: roles.length, status: roles.some((r: any) => r.verification_status === "needs_confirmation") ? "Explicit + needs confirmation" : "Explicit", src: "Experience section" },
                { cat: "Experience bullets", count: stats.bullet_count ?? 0, status: "Explicit (with metric flags)", src: "Experience section" },
                { cat: "Education", count: stats.education_count ?? 0, status: "Explicit / needs confirmation", src: "Education section" },
                { cat: "Certifications", count: stats.certification_count ?? 0, status: "Explicit", src: "Certifications section" },
                { cat: "Projects", count: stats.project_count ?? 0, status: "Explicit", src: "Projects section" },
                { cat: "Missing sections", count: missing.length, status: "Missing", src: missing.join(", ") || "—" },
              ].map((row) => (
                <tr key={row.cat}>
                  <td className="strong" style={{ fontWeight: 600 }}>{row.cat}</td>
                  <td>{row.count}</td>
                  <td>{row.status}</td>
                  <td className="muted">{row.src}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <CardHead title="Verify or reuse this evidence" icon={<ClipboardList size={17} color={PALETTE.indigo600} />} />
        <p className="muted small">Open the <Link to="/discovery" className="btn-link">Experience Discovery → Evidence Bank</Link> to confirm inferred skills, add supporting evidence, or approve newly discovered experience. You can also <Link to="/profile" className="btn-link">import this resume into your profile</Link>.</p>
      </Card>
    </div>
  );
}
