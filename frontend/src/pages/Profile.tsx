import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BriefcaseBusiness,
  Check,
  CheckCircle2,
  FileInput,
  GraduationCap,
  Plus,
  Save,
  ShieldCheck,
  Sparkles,
  Trash2,
  UserRound,
  Wrench,
} from "lucide-react";
import { api, errorMessage } from "../api";
import { Badge, Button, Callout, Card, CardHead, ChipsInput, EmptyState, ErrorBanner, Field, Loading, Modal, ProgressBar, ScoreRing, useAsync, useToast } from "../ui";

const EMPTY_WORK = { employer: "", title: "", location: "", start_date: "", end_date: "", is_current: false, bullets: [] as string[], summary: "" };
const EMPTY_EDU = { institution: "", degree: "", field_of_study: "", location: "", year: "" };
const EMPTY_CERT = { name: "", issuer: "", year: "" };

function IndustryPicker({ options, selected, onChange }: { options: Array<{ id: string; name: string }>; selected: string[]; onChange: (next: string[]) => void }) {
  const toggle = (id: string) => onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  return (
    <div className="row" style={{ gap: 7 }}>
      {options.map((opt) => {
        const active = selected.includes(opt.id);
        return (
          <button
            type="button"
            key={opt.id}
            onClick={() => toggle(opt.id)}
            className="chip"
            style={active ? { background: "linear-gradient(135deg,#5b5bf0,#7c3aed)", color: "#fff", borderColor: "transparent", boxShadow: "0 8px 16px -10px rgba(91,91,240,.8)" } : undefined}
          >
            {active && <Check size={13} />}
            {opt.name}
          </button>
        );
      })}
    </div>
  );
}

export default function ProfilePage() {
  const { toast } = useToast();
  const bundle = useAsync(() => api.get("/profile"), []);
  const industriesRes = useAsync(() => api.get("/industries"), []);
  const resumesRes = useAsync(() => api.get("/resumes"), []);
  const [form, setForm] = useState<any | null>(null);
  const [completeness, setCompleteness] = useState<any | null>(null);
  const [savedSnapshot, setSavedSnapshot] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [importResumeId, setImportResumeId] = useState<string>("");
  const [importOverwrite, setImportOverwrite] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState<any | null>(null);

  useEffect(() => {
    if (bundle.data) {
      setForm(JSON.parse(JSON.stringify(bundle.data.profile)));
      setCompleteness(bundle.data.completeness);
      setSavedSnapshot(JSON.stringify(bundle.data.profile));
    }
  }, [bundle.data]);

  const industryOptions = useMemo(() => (industriesRes.data?.industries || []).map((i: any) => ({ id: i.id, name: i.name })), [industriesRes.data]);
  const resumes = resumesRes.data?.resumes || [];
  const dirty = form != null && JSON.stringify(form) !== savedSnapshot;

  if (bundle.loading && !form) return <Loading label="Loading your profile…" />;
  if (bundle.error && !form) return <ErrorBanner message={bundle.error} onRetry={bundle.reload} />;
  if (!form) return null;

  const update = (patch: Record<string, any>) => setForm((prev: any) => ({ ...prev, ...patch }));

  const save = async (extra: Record<string, any> = {}) => {
    setSaving(true);
    setError(null);
    try {
      const payload = { ...form, ...extra };
      payload.years_experience = payload.years_experience === "" || payload.years_experience == null ? null : Number(payload.years_experience);
      const res = await api.put("/profile", payload);
      setForm(JSON.parse(JSON.stringify(res.profile)));
      setCompleteness(res.completeness);
      setSavedSnapshot(JSON.stringify(res.profile));
      toast("Profile saved.", "success");
      bundle.reload();
      return res;
    } catch (err) {
      setError(errorMessage(err));
      toast(errorMessage(err), "error");
      return null;
    } finally {
      setSaving(false);
    }
  };

  const runImport = async () => {
    if (!importResumeId) return;
    setImporting(true);
    try {
      const res = await api.post("/profile/import-from-resume", { resume_id: importResumeId, overwrite: importOverwrite });
      setImportResult(res);
      toast(`Imported ${res.imported_fields.length} field(s) from your resume.`, "success");
      const fresh = await api.get("/profile");
      setForm(JSON.parse(JSON.stringify(fresh.profile)));
      setCompleteness(fresh.completeness);
      setSavedSnapshot(JSON.stringify(fresh.profile));
      bundle.reload();
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setImporting(false);
    }
  };

  const openImport = () => {
    setImportResult(null);
    setImportOverwrite(false);
    setImportResumeId(resumes.find((r: any) => r.is_master)?.id || resumes[0]?.id || "");
    setImportOpen(true);
  };

  const work = form.work_experience || [];
  const education = form.education || [];
  const certifications = form.certifications || [];

  const setWork = (idx: number, patch: Record<string, any>) => update({ work_experience: work.map((r: any, i: number) => (i === idx ? { ...r, ...patch } : r)) });
  const setEdu = (idx: number, patch: Record<string, any>) => update({ education: education.map((r: any, i: number) => (i === idx ? { ...r, ...patch } : r)) });
  const setCert = (idx: number, patch: Record<string, any>) => update({ certifications: certifications.map((r: any, i: number) => (i === idx ? { ...r, ...patch } : r)) });

  const nextSteps = completeness?.next_steps || [];
  const percent = completeness?.percent ?? 0;
  const topStep = nextSteps[0];

  return (
    <div className="stack-lg">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="page-eyebrow"><UserRound size={13} /> My Profile</div>
          <h1 className="page-title">Your professional profile</h1>
          <p className="page-sub">One structured source of truth for your experience, skills, targets and preferences. Import from a resume to skip manual entry — you stay in control of every field.</p>
        </div>
        <div className="page-actions">
          <Button onClick={openImport}><FileInput /> Import from resume</Button>
          <Button variant="primary" onClick={() => save()} loading={saving} disabled={!dirty && !!form.onboarding_completed}><Save /> {dirty ? "Save changes" : "Saved"}</Button>
        </div>
      </div>

      {dirty && (
        <Callout kind="warn">
          You have unsaved changes. <button className="btn-link" onClick={() => save()}>Save now</button> to update your completeness score and recommendations.
        </Callout>
      )}
      {error && <ErrorBanner message={error} />}

      {!form.onboarding_completed && (
        <Card className="card-pad" style={{ background: "linear-gradient(135deg,#f7f7ff,#f2f9ff)", borderColor: "#dfe3fb" }}>
          <div className="between">
            <div className="grow">
              <div className="page-eyebrow" style={{ marginBottom: 4 }}><Sparkles size={13} /> Guided onboarding</div>
              <h3 style={{ fontSize: 18 }}>{percent >= 85 ? "Almost there — review and confirm your profile" : topStep ? `Next step: ${topStep.label}` : "Complete your profile"}</h3>
              <p className="muted small mt-1">{topStep ? topStep.hint : "Your profile is in great shape."} You can update any section at any time.</p>
              <div className="row mt-2">
                {["Basics & summary", "Experience", "Education & certifications", "Skills", "Career targets"].map((label, i) => (
                  <a key={label} href={`#section-${i}`} className="pill" style={{ fontSize: 11.8 }}>{i + 1}. {label}</a>
                ))}
              </div>
            </div>
            <Button variant="success" loading={saving} onClick={() => save({ onboarding_completed: true })}><CheckCircle2 /> Mark onboarding complete</Button>
          </div>
        </Card>
      )}

      <div className="grid grid-2-1" style={{ alignItems: "start" }}>
        <div className="stack-lg">
          {/* Basics */}
          <Card id="section-0" className="section-anchor">
            <CardHead title="Basics & professional summary" sub="How you appear at the top of your resume and profile." icon={<UserRound size={17} color="#5b5bf0" />} />
            <div className="form-grid">
              <Field label="Full name"><input className="input" value={form.full_name} onChange={(e) => update({ full_name: e.target.value })} placeholder="e.g. Jordan Avery" /></Field>
              <Field label="Current professional title"><input className="input" value={form.current_title} onChange={(e) => update({ current_title: e.target.value })} placeholder="e.g. Operations Coordinator, Registered Nurse, Data Analyst" /></Field>
              <Field label="Email"><input className="input" type="email" value={form.email} onChange={(e) => update({ email: e.target.value })} placeholder="you@example.com" /></Field>
              <Field label="Phone"><input className="input" value={form.phone} onChange={(e) => update({ phone: e.target.value })} placeholder="+1 555 010 0000" /></Field>
              <Field label="Location"><input className="input" value={form.location} onChange={(e) => update({ location: e.target.value })} placeholder="City, Region" /></Field>
              <Field label="Years of experience" hint="Total relevant experience. Leave blank if unsure."><input className="input" type="number" min={0} max={70} step={0.5} value={form.years_experience ?? ""} onChange={(e) => update({ years_experience: e.target.value === "" ? null : Number(e.target.value) })} placeholder="e.g. 6" /></Field>
              <Field label="LinkedIn URL" className="span-2"><input className="input" value={form.linkedin_url} onChange={(e) => update({ linkedin_url: e.target.value })} placeholder="https://www.linkedin.com/in/your-profile" /></Field>
              <Field label="Portfolio / website" optional className="span-2"><input className="input" value={form.website} onChange={(e) => update({ website: e.target.value })} placeholder="https://your-portfolio.example" /></Field>
              <Field label="Professional summary" hint="3–5 lines on who you are, your strongest evidence-backed skills and what you are targeting." className="span-2">
                <textarea className="textarea" rows={4} value={form.summary} onChange={(e) => update({ summary: e.target.value })} placeholder="Describe your experience and strengths in your own words…" />
              </Field>
            </div>
          </Card>

          {/* Experience */}
          <Card id="section-1" className="section-anchor">
            <CardHead
              title="Employment history"
              sub="Roles, dates and accomplishment bullets. Use real numbers wherever you can."
              icon={<BriefcaseBusiness size={17} color="#0d9488" />}
              actions={<Button size="sm" onClick={() => update({ work_experience: [...work, { ...EMPTY_WORK, bullets: [] }] })}><Plus /> Add role</Button>}
            />
            {work.length === 0 ? (
              <EmptyState icon={<BriefcaseBusiness />} title="No roles yet" description="Add your work history manually or import it from your resume." action={<Button variant="primary" size="sm" onClick={() => update({ work_experience: [{ ...EMPTY_WORK, bullets: [] }] })}><Plus /> Add your first role</Button>} />
            ) : (
              <div className="stack">
                {work.map((role: any, idx: number) => (
                  <div key={idx} style={{ border: "1px solid var(--border)", borderRadius: 14, padding: 15, background: "#fcfcff" }}>
                    <div className="between mb-2">
                      <Badge tone="indigo">Role {idx + 1}</Badge>
                      <Button size="sm" variant="ghost" onClick={() => update({ work_experience: work.filter((_: any, i: number) => i !== idx) })}><Trash2 /> Remove</Button>
                    </div>
                    <div className="form-grid">
                      <Field label="Employer"><input className="input" value={role.employer} onChange={(e) => setWork(idx, { employer: e.target.value })} placeholder="Company or organization" /></Field>
                      <Field label="Job title"><input className="input" value={role.title} onChange={(e) => setWork(idx, { title: e.target.value })} placeholder="Your title" /></Field>
                      <Field label="Location"><input className="input" value={role.location} onChange={(e) => setWork(idx, { location: e.target.value })} placeholder="City, Region or Remote" /></Field>
                      <div className="form-grid" style={{ gap: 10 }}>
                        <Field label="Start date"><input className="input" value={role.start_date} onChange={(e) => setWork(idx, { start_date: e.target.value })} placeholder="Jan 2021" /></Field>
                        <Field label="End date"><input className="input" value={role.end_date} disabled={role.is_current} onChange={(e) => setWork(idx, { end_date: e.target.value })} placeholder="Present" /></Field>
                      </div>
                      <label className="row small span-2" style={{ gap: 7 }}>
                        <input type="checkbox" className="checkbox" checked={!!role.is_current} onChange={(e) => setWork(idx, { is_current: e.target.checked, end_date: e.target.checked ? "" : role.end_date })} /> I currently work here
                      </label>
                      <Field label="Accomplishments & responsibilities" hint="One bullet per line. Include scale, tools and measurable outcomes where possible." className="span-2">
                        <textarea className="textarea" rows={4} value={(role.bullets || []).join("\n")} onChange={(e) => setWork(idx, { bullets: e.target.value.split("\n").map((s) => s.replace(/^[•\-*]\s*/, "")) })} placeholder={"Led …\nReduced … by …%\nCollaborated with …"} />
                      </Field>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {/* Education & certifications */}
          <Card id="section-2" className="section-anchor">
            <CardHead title="Education & certifications" sub="Degrees, licenses and credentials." icon={<GraduationCap size={17} color="#7c3aed" />} />
            <div className="stack">
              {education.map((edu: any, idx: number) => (
                <div key={idx} style={{ border: "1px solid var(--border)", borderRadius: 14, padding: 14, background: "#fcfcff" }}>
                  <div className="between mb-2"><Badge tone="violet">Education {idx + 1}</Badge><Button size="sm" variant="ghost" onClick={() => update({ education: education.filter((_: any, i: number) => i !== idx) })}><Trash2 /> Remove</Button></div>
                  <div className="form-grid">
                    <Field label="Degree / credential"><input className="input" value={edu.degree} onChange={(e) => setEdu(idx, { degree: e.target.value })} placeholder="e.g. B.S. in Nursing" /></Field>
                    <Field label="Institution"><input className="input" value={edu.institution} onChange={(e) => setEdu(idx, { institution: e.target.value })} placeholder="College or university" /></Field>
                    <Field label="Field of study" optional><input className="input" value={edu.field_of_study} onChange={(e) => setEdu(idx, { field_of_study: e.target.value })} placeholder="Major or specialization" /></Field>
                    <div className="form-grid" style={{ gap: 10 }}>
                      <Field label="Location" optional><input className="input" value={edu.location} onChange={(e) => setEdu(idx, { location: e.target.value })} placeholder="City, Region" /></Field>
                      <Field label="Year" optional><input className="input" value={edu.year} onChange={(e) => setEdu(idx, { year: e.target.value })} placeholder="2022" /></Field>
                    </div>
                  </div>
                </div>
              ))}
              <div><Button size="sm" onClick={() => update({ education: [...education, { ...EMPTY_EDU }] })}><Plus /> Add education</Button></div>
              <hr className="hr-soft" />
              {certifications.map((cert: any, idx: number) => (
                <div key={idx} style={{ border: "1px solid var(--border)", borderRadius: 14, padding: 14, background: "#fcfcff" }}>
                  <div className="between mb-2"><Badge tone="teal">Certification {idx + 1}</Badge><Button size="sm" variant="ghost" onClick={() => update({ certifications: certifications.filter((_: any, i: number) => i !== idx) })}><Trash2 /> Remove</Button></div>
                  <div className="form-grid" style={{ gridTemplateColumns: "1.5fr 1.5fr 0.7fr" }}>
                    <Field label="Certification name"><input className="input" value={cert.name} onChange={(e) => setCert(idx, { name: e.target.value })} placeholder="e.g. Certified Public Accountant (CPA)" /></Field>
                    <Field label="Issuing organization" optional><input className="input" value={cert.issuer} onChange={(e) => setCert(idx, { issuer: e.target.value })} placeholder="Issuer" /></Field>
                    <Field label="Year" optional><input className="input" value={cert.year} onChange={(e) => setCert(idx, { year: e.target.value })} placeholder="2024" /></Field>
                  </div>
                </div>
              ))}
              <div><Button size="sm" onClick={() => update({ certifications: [...certifications, { ...EMPTY_CERT }] })}><Plus /> Add certification</Button></div>
            </div>
          </Card>

          {/* Skills */}
          <Card id="section-3" className="section-anchor">
            <CardHead title="Skills" sub="Technical and non-technical capabilities. Only list skills you can genuinely evidence." icon={<Wrench size={17} color="#d97706" />} />
            <div className="stack">
              <Field label="Technical skills & tools" hint="Software, equipment, methods, platforms, domain techniques.">
                <ChipsInput values={form.technical_skills || []} onChange={(v) => update({ technical_skills: v })} placeholder="e.g. Excel, Epic, Python, QuickBooks, CAD" />
              </Field>
              <Field label="Non-technical skills" hint="Leadership, communication, coordination, teaching, problem solving and similar strengths.">
                <ChipsInput values={form.nontechnical_skills || []} onChange={(v) => update({ nontechnical_skills: v })} placeholder="e.g. Team Leadership, Stakeholder Communication" />
              </Field>
              <Field label="Other skills" optional hint="Anything that does not fit the two groups above.">
                <ChipsInput values={form.skills || []} onChange={(v) => update({ skills: v })} placeholder="Add a skill" />
              </Field>
              <Callout kind="neutral">
                <ShieldCheck size={14} style={{ display: "inline", marginRight: 4 }} /> Futurionyx only turns listed skills into resume claims. Skills inferred from your resume text are separated and marked as inferred until you confirm them.
              </Callout>
            </div>
          </Card>

          {/* Targets */}
          <Card id="section-4" className="section-anchor">
            <CardHead title="Career targets & preferences" sub="These drive gap analysis, industry intelligence, job matching and resume tailoring." icon={<Sparkles size={17} color="#5b5bf0" />} />
            <div className="stack">
              <div>
                <div className="field-label mb-1">Industries you have worked in</div>
                {industriesRes.loading ? <Loading compact label="Loading industries…" /> : <IndustryPicker options={industryOptions} selected={form.industries_worked || []} onChange={(v) => update({ industries_worked: v })} />}
              </div>
              <div>
                <div className="field-label mb-1">Target industries</div>
                <IndustryPicker options={industryOptions} selected={form.target_industries || []} onChange={(v) => update({ target_industries: v })} />
              </div>
              <Field label="Target job titles" hint="Add the titles you want to be considered for — across industries if you are exploring.">
                <ChipsInput values={form.target_job_titles || []} onChange={(v) => update({ target_job_titles: v })} placeholder="e.g. Data Analyst, Care Coordinator, Operations Manager" />
              </Field>
              <Field label="Preferred locations" optional>
                <ChipsInput values={form.preferred_locations || []} onChange={(v) => update({ preferred_locations: v })} placeholder="e.g. Remote, Austin TX, London" />
              </Field>
              <div className="form-grid">
                <Field label="Work authorization / right to work" optional hint="Voluntary. Only stored if you choose to provide it.">
                  <input className="input" value={form.work_authorization} onChange={(e) => update({ work_authorization: e.target.value })} placeholder="e.g. Authorized to work in the US" />
                </Field>
                <Field label="Will you need sponsorship?" optional hint="Voluntary.">
                  <select className="select" value={form.sponsorship_needed} onChange={(e) => update({ sponsorship_needed: e.target.value })}>
                    <option value="">Prefer not to say</option>
                    <option value="no">No sponsorship needed</option>
                    <option value="yes">Yes, I will need sponsorship</option>
                    <option value="unsure">Not sure yet</option>
                  </select>
                </Field>
                <Field label="Career objectives" hint="What do you want from your next move? This guides recommendations and transition plans." className="span-2">
                  <textarea className="textarea" rows={3} value={form.career_objectives} onChange={(e) => update({ career_objectives: e.target.value })} placeholder="e.g. Move into healthcare operations leadership within two years, building on scheduling and vendor coordination experience." />
                </Field>
              </div>
            </div>
          </Card>

          <div className="between">
            <span className="muted small">{dirty ? "You have unsaved changes." : "All changes saved."}</span>
            <div className="row">
              <Button variant="primary" size="lg" onClick={() => save()} loading={saving} disabled={!dirty}><Save /> Save profile</Button>
            </div>
          </div>
        </div>

        {/* Sidebar */}
        <div className="stack-lg" style={{ position: "sticky", top: 84 }}>
          <Card className="center">
            <ScoreRing score={percent} size={132} label="Complete" tone={percent >= 80 ? "green" : percent >= 55 ? "teal" : percent >= 30 ? "amber" : "rose"} />
            <h3 style={{ fontSize: 17, marginTop: 10 }}>Profile completeness</h3>
            <p className="muted small mt-1">{completeness?.earned} of {completeness?.total} points earned. Higher completeness unlocks sharper gap analyses, roadmaps and matches.</p>
            <div className="mt-2"><ProgressBar value={percent} tone={percent >= 80 ? "green" : percent >= 55 ? "teal" : "amber"} /></div>
          </Card>

          <Card>
            <CardHead title="What to add next" sub="Sorted by impact on your score." />
            {nextSteps.length === 0 ? (
              <div className="callout callout-success"><CheckCircle2 size={16} /><div>Your profile is complete. Keep it current as your experience grows.</div></div>
            ) : (
              <div className="stack-sm">
                {nextSteps.map((s: any) => (
                  <div key={s.key} className="between" style={{ alignItems: "flex-start", gap: 8 }}>
                    <div>
                      <div className="strong small">{s.label}</div>
                      <div className="muted tiny">{s.hint}</div>
                    </div>
                    <Badge tone="amber">+{s.weight}</Badge>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card>
            <CardHead title="Import from resume" sub="Populate empty fields from an uploaded resume in seconds." icon={<FileInput size={17} color="#0d9488" />} />
            {resumes.length === 0 ? (
              <>
                <p className="muted small">You have not uploaded a resume yet.</p>
                <Link to="/resume" className="mt-2" style={{ display: "inline-block" }}><Button size="sm" variant="primary">Go to Resume Intelligence <ArrowRight /></Button></Link>
              </>
            ) : (
              <>
                <p className="muted small">You have {resumes.length} resume{resumes.length > 1 ? "s" : ""}. Imported data is taken directly from your resume — nothing is invented.</p>
                <Button className="mt-2" size="sm" onClick={openImport}><FileInput /> Import from resume</Button>
              </>
            )}
          </Card>

          <Card>
            <div className="row" style={{ alignItems: "flex-start" }}>
              <ShieldCheck size={18} color="#0d9488" style={{ marginTop: 2 }} />
              <div>
                <div className="strong small">Your data stays yours</div>
                <p className="muted tiny mt-1">Profile data is stored locally, never shared across users, and can be exported or deleted at any time from Settings.</p>
              </div>
            </div>
          </Card>
        </div>
      </div>

      {/* Import modal */}
      <Modal
        open={importOpen}
        title="Import profile from resume"
        onClose={() => !importing && setImportOpen(false)}
        footer={
          <>
            <Button onClick={() => setImportOpen(false)} disabled={importing}>Close</Button>
            <Button variant="primary" onClick={runImport} loading={importing} disabled={!importResumeId}>{importResult ? "Import again" : "Import into profile"}</Button>
          </>
        }
      >
        <div className="stack">
          <p className="muted small">Choose a resume. Futurionyx fills only the fields you do not already have unless you enable overwrite. Skills are imported from explicitly listed skills only.</p>
          <Field label="Resume">
            <select className="select" value={importResumeId} onChange={(e) => setImportResumeId(e.target.value)}>
              {resumes.map((r: any) => (
                <option key={r.id} value={r.id}>{r.title}{r.is_master ? " (master)" : ""} · {r.version_count} version{r.version_count > 1 ? "s" : ""}</option>
              ))}
            </select>
          </Field>
          <label className="row small" style={{ gap: 8 }}>
            <input type="checkbox" className="checkbox" checked={importOverwrite} onChange={(e) => setImportOverwrite(e.target.checked)} /> Overwrite existing profile fields with resume values
          </label>
          {importResult && (
            <Callout kind="success">
              <strong>Imported:</strong> {importResult.imported_fields.length ? importResult.imported_fields.join(", ") : "nothing new"}.
              {importResult.suggested_industries?.length > 0 && (
                <div className="mt-1">
                  Suggested industries detected from your resume: {importResult.suggested_industries.map((i: any) => i.name).join(", ")}. Add them under "Industries you have worked in" above.
                </div>
              )}
              {importResult.skipped?.length > 0 && <div className="mt-1">{importResult.skipped[0]}</div>}
            </Callout>
          )}
        </div>
      </Modal>
    </div>
  );
}
