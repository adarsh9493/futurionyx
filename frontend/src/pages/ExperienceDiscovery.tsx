import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  BadgeCheck,
  Bot,
  Check,
  CheckCircle2,
  Database,
  FileSearch,
  Info,
  MessageSquareText,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  User,
  X,
} from "lucide-react";
import { api, errorMessage } from "../api";
import { Badge, Button, Callout, Card, CardHead, ChipsInput, EmptyState, ErrorBanner, Field, Loading, Modal, Tabs, useToast, type Tone } from "../ui";
import { timeAgo } from "../format";
import { PALETTE } from "../theme";

type TabId = "discover" | "bank";

const VERIFY_TONES: Record<string, Tone> = { verified: "green", explicit: "teal", inferred: "violet", needs_confirmation: "amber", rejected: "neutral" };
const SOURCE_TONES: Record<string, Tone> = { discovery: "green", manual: "indigo", resume: "slate" };

/* ------------------------------------------------------------------ */
/* Evidence modal (add / edit)                                         */
/* ------------------------------------------------------------------ */
function EvidenceModal({ open, item, categories, onClose, onSaved }: { open: boolean; item: any | null; categories: Array<{ id: string; label: string }>; onClose: () => void; onSaved: () => void }) {
  const { toast } = useToast();
  const [category, setCategory] = useState("achievement");
  const [statement, setStatement] = useState("");
  const [title, setTitle] = useState("");
  const [skills, setSkills] = useState<string[]>([]);
  const [tools, setTools] = useState<string[]>([]);
  const [metrics, setMetrics] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setCategory(item?.category || "achievement");
    setStatement(item?.statement || "");
    setTitle(item?.title || "");
    setSkills(item?.skills || []);
    setTools(item?.tools || []);
    setMetrics(item?.metrics_text || "");
    setError(null);
  }, [open, item]);

  const submit = async () => {
    if (statement.trim().length < 8) {
      setError("Describe the evidence in at least a few words.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const payload = { category, title: title.trim() || null, statement: statement.trim(), skills, tools, metrics_text: metrics.trim() || null };
      if (item) {
        await api.patch(`/evidence/${item.id}`, payload);
        toast("Evidence updated.", "success");
      } else {
        await api.post("/evidence", payload);
        toast("Evidence added to your bank as verified.", "success");
      }
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      title={item ? "Edit evidence" : "Add evidence to your bank"}
      onClose={() => !saving && onClose()}
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>Cancel</Button>
          <Button variant="primary" onClick={submit} loading={saving}><Check /> {item ? "Save changes" : "Add to evidence bank"}</Button>
        </>
      }
    >
      <div className="stack">
        <div className="form-grid">
          <Field label="Category">
            <select className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
              {categories.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
            </select>
          </Field>
          <Field label="Short title" optional><input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Falls-prevention initiative" /></Field>
          <Field label="Evidence statement" hint="One clear statement you could defend in an interview. Include real numbers only if accurate." className="span-2">
            <textarea className="textarea" rows={4} value={statement} onChange={(e) => setStatement(e.target.value)} placeholder="Led a falls-prevention initiative that reduced patient falls by 22% on a 32-bed unit." />
          </Field>
          <Field label="Skills" hint="Press Enter after each skill."><ChipsInput values={skills} onChange={setSkills} placeholder="e.g. Patient Safety" /></Field>
          <Field label="Tools / technologies" hint="Optional."><ChipsInput values={tools} onChange={setTools} placeholder="e.g. Epic, Excel" /></Field>
          <Field label="Measurable result" optional hint="Leave blank to auto-detect from the statement." className="span-2"><input className="input" value={metrics} onChange={(e) => setMetrics(e.target.value)} placeholder="e.g. 22% fewer falls" /></Field>
        </div>
        {error && <ErrorBanner message={error} />}
        <Callout kind="neutral">Manual entries are stored as <strong>verified by you</strong>. They can be reused across gap analyses, job matches, career plans and evidence-based resume tailoring.</Callout>
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------------ */
/* Main page                                                           */
/* ------------------------------------------------------------------ */
export default function ExperienceDiscovery() {
  const { toast } = useToast();
  const [params, setParams] = useSearchParams();
  const tab = (params.get("tab") === "bank" ? "bank" : "discover") as TabId;
  const setTab = (next: TabId) => setParams(next === "bank" ? { tab: "bank" } : {});

  /* ---------------- discovery state ---------------- */
  const [sessions, setSessions] = useState<any[]>([]);
  const [meta, setMeta] = useState<{ question_count: number; coverage_labels: Record<string, string> } | null>(null);
  const [session, setSession] = useState<any | null>(null);
  const [sessionLoading, setSessionLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [context, setContext] = useState("");
  const [starting, setStarting] = useState(false);
  const [answer, setAnswer] = useState("");
  const [sending, setSending] = useState(false);
  const [reviewing, setReviewing] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<any>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  /* ---------------- bank state ---------------- */
  const [evidence, setEvidence] = useState<any | null>(null);
  const [bankLoading, setBankLoading] = useState(false);
  const [bankError, setBankError] = useState<string | null>(null);
  const [filters, setFilters] = useState({ category: "", status: "", source_type: "", q: "" });
  const [searchDraft, setSearchDraft] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editItem, setEditItem] = useState<any | null>(null);
  const [pageSize, setPageSize] = useState(40);

  const loadSessions = useCallback(async (preferSessionId?: string | null) => {
    try {
      const res = await api.get("/discovery/sessions");
      setSessions(res.sessions || []);
      setMeta({ question_count: res.question_count, coverage_labels: res.coverage_labels || {} });
      const list = res.sessions || [];
      const targetId = preferSessionId || (session?.id && list.some((s: any) => s.id === session.id) ? session.id : list[0]?.id);
      if (targetId) {
        setSessionLoading(true);
        const detail = await api.get(`/discovery/sessions/${targetId}`);
        setSession(detail);
      } else {
        setSession(null);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSessionLoading(false);
    }
  }, [session?.id]);

  useEffect(() => {
    loadSessions();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (session?.messages?.length) chatEndRef.current?.scrollIntoView({ block: "nearest" });
  }, [session?.messages?.length]);

  const loadEvidence = useCallback(async () => {
    setBankLoading(true);
    setBankError(null);
    try {
      const qs = new URLSearchParams();
      if (filters.category) qs.set("category", filters.category);
      if (filters.status) qs.set("status", filters.status);
      if (filters.source_type) qs.set("source_type", filters.source_type);
      if (filters.q) qs.set("q", filters.q);
      const res = await api.get(`/evidence?${qs.toString()}`);
      setEvidence(res);
    } catch (err) {
      setBankError(errorMessage(err));
    } finally {
      setBankLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    if (tab === "bank") loadEvidence();
  }, [tab, loadEvidence]);

  useEffect(() => {
    const handle = window.setTimeout(() => setFilters((f) => (f.q === searchDraft ? f : { ...f, q: searchDraft.trim() })), 350);
    return () => window.clearTimeout(handle);
  }, [searchDraft]);

  const openSession = async (id: string) => {
    setSessionLoading(true);
    setError(null);
    try {
      setSession(await api.get(`/discovery/sessions/${id}`));
      setEditingId(null);
      setTab("discover");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSessionLoading(false);
    }
  };

  const startSession = async () => {
    setStarting(true);
    setError(null);
    try {
      const detail = await api.post("/discovery/sessions", context.trim() ? { target_context: context.trim() } : {});
      setSession(detail);
      setContext("");
      setEditingId(null);
      await loadSessions(detail.id);
      toast("Discovery session started. Answer at your own pace.", "success");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setStarting(false);
    }
  };

  const sendAnswer = async () => {
    if (!session || !answer.trim()) return;
    setSending(true);
    setError(null);
    try {
      const detail = await api.post(`/discovery/sessions/${session.id}/respond`, { content: answer.trim() });
      setAnswer("");
      setSession(detail);
      const created = detail.last_proposals?.length || 0;
      if (created > 0) toast(`${created} proposal${created === 1 ? "" : "s"} captured — approve, edit or reject below. Nothing is saved yet.`, "info");
      else toast("No concrete statement was extracted. Try adding what you did and what happened.", "info");
      loadSessions(session.id);
    } catch (err) {
      setError(errorMessage(err));
      toast(errorMessage(err), "error");
    } finally {
      setSending(false);
    }
  };

  const reviewProposal = async (proposal: any, action: "approve" | "reject", edited?: any) => {
    setReviewing(proposal.id);
    try {
      const payload: any = { action };
      if (edited) payload.edited = edited;
      await api.post(`/discovery/proposals/${proposal.id}/review`, payload);
      toast(action === "approve" ? "Approved and saved to your verified evidence bank." : "Proposal rejected — nothing was saved.", action === "approve" ? "success" : "info");
      setEditingId(null);
      const detail = await api.get(`/discovery/sessions/${session.id}`);
      setSession(detail);
      loadSessions(session.id);
      if (tab === "bank") loadEvidence();
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setReviewing(null);
    }
  };

  const startEdit = (p: any) => {
    setEditingId(p.id);
    setEditDraft({ category: p.category, title: p.title || "", statement: p.statement, skills: [...(p.skills || [])], tools: [...(p.tools || [])], metrics_text: p.metrics_text || "" });
  };

  const deleteEvidence = async (item: any) => {
    if (!window.confirm(`Remove this evidence item from your bank?\n\n"${item.statement.slice(0, 140)}"`)) return;
    try {
      await api.del(`/evidence/${item.id}`);
      toast("Evidence removed.", "success");
      loadEvidence();
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  const categories = evidence?.categories || [];
  const evidenceItems = evidence?.items || [];
  const shownItems = evidenceItems.slice(0, pageSize);
  const pendingTotal = sessions.reduce((sum, s) => sum + (s.proposals_pending || 0), 0);

  /* ---------------- render ---------------- */
  return (
    <div className="stack-lg">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="page-eyebrow"><MessageSquareText size={13} /> Experience Discovery</div>
          <h1 className="page-title">Surface the experience your resume forgot</h1>
          <p className="page-sub">Answer one thoughtful question at a time. Futurionyx reflects your own words back as proposals — you approve, edit or reject each one before anything is saved to your reusable evidence bank.</p>
        </div>
        <div className="page-actions">
          <Tabs
            tabs={[
              { id: "discover" as TabId, label: "Discovery conversation", icon: <MessageSquareText />, count: pendingTotal || undefined },
              { id: "bank" as TabId, label: "Evidence Bank", icon: <Database />, count: evidence?.all_total },
            ]}
            active={tab}
            onChange={setTab}
          />
        </div>
      </div>

      {error && tab === "discover" && <ErrorBanner message={error} onRetry={() => (session ? openSession(session.id) : loadSessions())} />}

      {tab === "discover" ? (
        <div className="grid grid-2-1" style={{ alignItems: "start" }}>
          {/* Conversation */}
          <div className="stack-lg">
            {sessionLoading && !session ? (
              <Card><Loading label="Loading conversation…" /></Card>
            ) : !session ? (
              <Card>
                <div className="center" style={{ padding: "16px 8px 6px" }}>
                  <div className="empty-icon"><MessageSquareText /></div>
                  <h2 style={{ fontSize: 21 }}>Start an experience discovery session</h2>
                  <p className="muted mt-1" style={{ maxWidth: 560, margin: "8px auto 0" }}>Futurionyx will ask {meta?.question_count || 18}+ questions — one at a time — and adapt follow-ups to your answers and to gaps in your resume. Each answer becomes reviewable evidence proposals, never auto-saved claims.</p>
                </div>
                <div className="stack mt-3" style={{ maxWidth: 560, margin: "18px auto 0" }}>
                  <Field label="What are you exploring?" optional hint="Optional context, e.g. 'Moving into operations leadership' or 'Validation roles in medical devices'.">
                    <input className="input" value={context} onChange={(e) => setContext(e.target.value)} placeholder="Target role, industry or career goal" maxLength={120} />
                  </Field>
                  <Button variant="primary" size="lg" onClick={startSession} loading={starting}><Sparkles /> Start discovery session</Button>
                </div>
                {meta && (
                  <div className="grid grid-3 mt-4" style={{ gap: 10 }}>
                    {Object.entries(meta.coverage_labels).slice(0, 6).map(([key, label]) => (
                      <div key={key} className="evidence-box" style={{ padding: "8px 10px" }}><div className="row" style={{ gap: 6, color: PALETTE.indigo600 }}><BadgeCheck size={13} /><span className="tiny strong">{label}</span></div></div>
                    ))}
                  </div>
                )}
              </Card>
            ) : (
              <Card>
                <div className="between" style={{ alignItems: "flex-start", marginBottom: 10 }}>
                  <div>
                    <div className="row" style={{ gap: 7 }}>
                      <h3 style={{ fontSize: 17 }}>{session.title}</h3>
                      <Badge tone={session.status === "completed" ? "green" : "indigo"}>{session.status === "completed" ? "Completed" : "Active"}</Badge>
                    </div>
                    <div className="muted small mt-1">
                      {session.counts.proposals} proposal{session.counts.proposals === 1 ? "" : "s"} · {session.counts.pending} pending · {session.counts.approved} approved · {session.counts.rejected} rejected
                    </div>
                  </div>
                  <Button size="sm" onClick={() => loadSessions()} title="Refresh"><RefreshCw /> Refresh</Button>
                </div>

                <div className="chat-wrap" style={{ minHeight: 240 }}>
                  {session.messages.map((m: any) => (
                    <div key={m.id} className={`msg ${m.role === "user" ? "user" : ""}`} style={m.role === "assistant" && m.meta?.kind === "proposals" ? { maxWidth: "100%" } : undefined}>
                      <div className="msg-avatar">{m.role === "user" ? <User /> : <Bot />}</div>
                      <div className="grow" style={{ minWidth: 0 }}>
                        <div className="msg-bubble" style={m.meta?.kind === "proposals" ? { borderRadius: 4 } : undefined}>
                          <div className="pre-wrap">{m.content}</div>
                          {m.meta?.kind === "question" && (
                            <div className="msg-meta">
                              <Badge tone="indigo">{m.meta.topic || "Question"}</Badge>
                              {m.meta.rationale && <span>{m.meta.rationale}</span>}
                            </div>
                          )}
                        </div>
                        {(m.proposals || []).map((p: any) => {
                          const editing = editingId === p.id;
                          return (
                            <div key={p.id} className={`proposal ${p.status} mt-2`}>
                              <div className="between" style={{ alignItems: "flex-start" }}>
                                <div className="row" style={{ gap: 6 }}>
                                  {editing ? (
                                    <select className="select input-sm" style={{ width: 150 }} value={editDraft.category} onChange={(e) => setEditDraft({ ...editDraft, category: e.target.value })}>
                                      {["achievement", "experience", "responsibility", "project", "skill", "tool", "metric"].map((c) => <option key={c} value={c}>{c}</option>)}
                                    </select>
                                  ) : (
                                    <Badge tone="indigo">{p.category}</Badge>
                                  )}
                                  {!editing && <span className="strong small">{p.title}</span>}
                                </div>
                                <div className="row" style={{ gap: 5 }}>
                                  <Badge tone={p.generated_by === "builtin" ? "neutral" : "violet"}>{p.generated_by === "builtin" ? "Built-in extraction" : `AI-assisted · ${p.generated_by}`}</Badge>
                                  <Badge tone={p.status === "approved" ? "green" : p.status === "rejected" ? "rose" : "amber"}>{p.status === "approved" ? "Saved as verified" : p.status === "rejected" ? "Rejected" : "Awaiting your review"}</Badge>
                                </div>
                              </div>

                              {editing ? (
                                <div className="stack-sm mt-2">
                                  <Field label="Statement"><textarea className="textarea" rows={3} value={editDraft.statement} onChange={(e) => setEditDraft({ ...editDraft, statement: e.target.value })} /></Field>
                                  <div className="form-grid">
                                    <Field label="Title"><input className="input" value={editDraft.title} onChange={(e) => setEditDraft({ ...editDraft, title: e.target.value })} /></Field>
                                    <Field label="Measurable result"><input className="input" value={editDraft.metrics_text} onChange={(e) => setEditDraft({ ...editDraft, metrics_text: e.target.value })} placeholder="Leave blank to auto-detect" /></Field>
                                    <Field label="Skills"><ChipsInput values={editDraft.skills} onChange={(v) => setEditDraft({ ...editDraft, skills: v })} /></Field>
                                    <Field label="Tools"><ChipsInput values={editDraft.tools} onChange={(v) => setEditDraft({ ...editDraft, tools: v })} /></Field>
                                  </div>
                                  <div className="row">
                                    <Button size="sm" variant="success" loading={reviewing === p.id} onClick={() => reviewProposal(p, "approve", editDraft)}><Check /> Save edits & approve</Button>
                                    <Button size="sm" variant="ghost" onClick={() => setEditingId(null)}>Cancel</Button>
                                  </div>
                                </div>
                              ) : (
                                <>
                                  <div className="mt-2" style={{ fontSize: 13.7, lineHeight: 1.58 }}>{p.statement}</div>
                                  <div className="row mt-2" style={{ gap: 5 }}>
                                    {p.metrics_text && <Badge tone="green"><Sparkles size={11} /> {p.metrics_text}</Badge>}
                                    {(p.skills || []).map((s: string) => <span className="chip" key={s} style={{ padding: "2px 8px", fontSize: 12 }}>{s}</span>)}
                                    {(p.tools || []).map((s: string) => <span className="chip" key={s} style={{ padding: "2px 8px", fontSize: 12, background: PALETTE.cyanSoft, borderColor: PALETTE.cyanBorder }}>{s}</span>)}
                                    <span className="tiny faint">confidence {Math.round((p.confidence || 0) * 100)}%</span>
                                  </div>
                                  {p.status === "proposed" && (
                                    <div className="row mt-2">
                                      <Button size="sm" variant="success" loading={reviewing === p.id} onClick={() => reviewProposal(p, "approve")}><ThumbsUp /> Approve</Button>
                                      <Button size="sm" onClick={() => startEdit(p)}><Pencil /> Edit & approve</Button>
                                      <Button size="sm" variant="danger" loading={reviewing === p.id} onClick={() => reviewProposal(p, "reject")}><ThumbsDown /> Reject</Button>
                                    </div>
                                  )}
                                  {p.status === "approved" && (
                                    <div className="row mt-2 small" style={{ color: PALETTE.successDark }}><CheckCircle2 size={14} /> Saved to your evidence bank as verified. Reuse it in gap analysis, matching and tailoring.</div>
                                  )}
                                </>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                  <div ref={chatEndRef} />
                </div>

                {session.status === "completed" || !session.current_question ? (
                  <Callout kind="success">
                    <div className="between">
                      <span>You've completed every prompt in this session. Review any pending proposals above, then start a new session whenever you want to explore more.</span>
                      <Button size="sm" variant="primary" onClick={() => { setSession(null); setEditingId(null); }}><Plus /> New session</Button>
                    </div>
                  </Callout>
                ) : (
                  <div className="composer mt-2">
                    <textarea
                      ref={textareaRef}
                      value={answer}
                      onChange={(e) => setAnswer(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                          e.preventDefault();
                          sendAnswer();
                        }
                      }}
                      placeholder="Answer in your own words — a specific example with what you did and what happened works best…"
                      rows={3}
                      maxLength={6000}
                    />
                    <div className="between" style={{ marginTop: 6 }}>
                      <span className="tiny faint">Your answer creates proposals only — nothing is saved until you approve. <span className="kbd">Ctrl</span> + <span className="kbd">Enter</span> to send.</span>
                      <Button variant="primary" onClick={sendAnswer} loading={sending} disabled={!answer.trim()}><Send /> Send answer</Button>
                    </div>
                  </div>
                )}
              </Card>
            )}
          </div>

          {/* Right rail */}
          <div className="stack-lg">
            <Card>
              <CardHead title="How discovery works" icon={<ShieldCheck size={17} color={PALETTE.teal} />} />
              <div className="stack-sm small">
                {[
                  ["1", "Questions adapt to you", "Uncovered themes in your resume are prioritised, and follow-ups respond to what you just wrote. One question at a time."],
                  ["2", "Your words become proposals", "Statements are taken from your own answer. If an AI provider is active it may only structure your words — numbers you did not state are rejected."],
                  ["3", "You decide what is true", "Approve, edit or reject every proposal. Only approved items enter the evidence bank as verified evidence."],
                  ["4", "Reuse everywhere", "Verified evidence feeds gap analysis, job matching, roadmaps and evidence-grounded resume tailoring."],
                ].map(([n, t, d]) => (
                  <div className="row-top" key={n}><span className="avatar-circle" style={{ width: 24, height: 24, fontSize: 11.5 }}>{n}</span><div><div className="strong">{t}</div><div className="muted tiny">{d}</div></div></div>
                ))}
              </div>
            </Card>

            <Card>
              <CardHead title="Sessions" sub={`${sessions.length} total · ${pendingTotal} pending proposal${pendingTotal === 1 ? "" : "s"}`} actions={<Button size="sm" variant="primary" onClick={() => { setSession(null); setTab("discover"); }}><Plus /> New</Button>} />
              {sessions.length === 0 ? (
                <div className="muted small">No sessions yet.</div>
              ) : (
                <div className="stack-sm">
                  {sessions.map((s: any) => (
                    <button key={s.id} onClick={() => openSession(s.id)} className="list-row" style={{ border: `1px solid ${session?.id === s.id ? PALETTE.indigo300 : "var(--border)"}`, background: session?.id === s.id ? PALETTE.indigo50 : PALETTE.surface, borderRadius: 12, textAlign: "left", width: "100%" }}>
                      <div className="grow">
                        <div className="strong small">{s.target_context || "Experience discovery"}</div>
                        <div className="tiny faint">{timeAgo(s.updated_at)} · {s.proposals_approved} approved · {s.proposals_pending} pending</div>
                      </div>
                      {s.status === "completed" ? <Badge tone="green">Done</Badge> : <Badge tone={s.proposals_pending ? "amber" : "indigo"}>{s.proposals_pending ? `${s.proposals_pending} pending` : "Active"}</Badge>}
                    </button>
                  ))}
                </div>
              )}
            </Card>

            <Card>
              <CardHead title="Tips for stronger answers" icon={<Info size={17} color={PALETTE.indigo600} />} />
              <div className="stack-sm small muted">
                <div>• Use a <strong>specific example</strong>: what was the situation, what did you do, what happened?</div>
                <div>• Include <strong>real numbers</strong> if you know them (how many, how much time, what percentage). Estimates are fine if you say so.</div>
                <div>• Mention <strong>tools, teams and stakeholders</strong> by name — they become searchable evidence.</div>
                <div>• If a question does not apply, say so and the next one will adapt.</div>
              </div>
            </Card>
          </div>
        </div>
      ) : (
        /* ----------------------------- Evidence bank ----------------------------- */
        <div className="grid-2-1" style={{ alignItems: "start" }}>
          <div className="stack-lg">
            <Card>
              <div className="between">
                <div className="row" style={{ gap: 8, flex: 1, minWidth: 240 }}>
                  <div style={{ position: "relative", flex: 1, minWidth: 200 }}>
                    <Search size={15} style={{ position: "absolute", left: 11, top: 12, color: PALETTE.textSecondary }} />
                    <input className="input" style={{ paddingLeft: 32 }} value={searchDraft} onChange={(e) => setSearchDraft(e.target.value)} placeholder="Search evidence statements…" />
                  </div>
                </div>
                <div className="row" style={{ gap: 7 }}>
                  <Button variant="primary" onClick={() => { setEditItem(null); setModalOpen(true); }}><Plus /> Add evidence</Button>
                </div>
              </div>
              <div className="row mt-2" style={{ gap: 8 }}>
                <select className="select input-sm" style={{ width: 170 }} value={filters.category} onChange={(e) => setFilters({ ...filters, category: e.target.value })}>
                  <option value="">All categories</option>
                  {categories.map((c: any) => <option key={c.id} value={c.id}>{c.label}</option>)}
                </select>
                <select className="select input-sm" style={{ width: 170 }} value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
                  <option value="">All statuses</option>
                  <option value="verified">Verified by you</option>
                  <option value="explicit">Stated on resume</option>
                  <option value="inferred">Inferred (needs confirmation)</option>
                  <option value="needs_confirmation">Needs confirmation</option>
                </select>
                <select className="select input-sm" style={{ width: 150 }} value={filters.source_type} onChange={(e) => setFilters({ ...filters, source_type: e.target.value })}>
                  <option value="">All sources</option>
                  <option value="resume">Resume (active)</option>
                  <option value="discovery">Discovery</option>
                  <option value="manual">Manual</option>
                </select>
                {(filters.category || filters.status || filters.source_type || filters.q) && (
                  <Button size="sm" variant="ghost" onClick={() => { setFilters({ category: "", status: "", source_type: "", q: "" }); setSearchDraft(""); setPageSize(40); }}><X /> Clear</Button>
                )}
              </div>
              {evidence && (
                <div className="row mt-2" style={{ gap: 6 }}>
                  <Badge tone="neutral">{evidence.all_total} total in bank</Badge>
                  <Badge tone="green">{evidence.status_counts?.verified || 0} verified by you</Badge>
                  <Badge tone="teal">{evidence.status_counts?.explicit || 0} stated on resume</Badge>
                  <Badge tone="violet">{evidence.status_counts?.inferred || 0} inferred</Badge>
                  {(filters.category || filters.status || filters.source_type || filters.q) && <Badge tone="indigo">{evidence.total} matching filter</Badge>}
                </div>
              )}
            </Card>

            {bankError && <ErrorBanner message={bankError} onRetry={loadEvidence} />}
            {bankLoading && !evidence ? (
              <Card><Loading label="Loading your evidence bank…" /></Card>
            ) : evidenceItems.length === 0 ? (
              <Card>
                <EmptyState
                  icon={<Database />}
                  title={evidence?.all_total ? "No evidence matches these filters" : "Your evidence bank is empty"}
                  description={evidence?.all_total ? "Try clearing the search or choosing a different category or source." : "Upload a resume (its explicit items sync automatically), approve proposals from Experience Discovery, or add verified evidence manually."}
                  action={evidence?.all_total ? <Button onClick={() => { setFilters({ category: "", status: "", source_type: "", q: "" }); setSearchDraft(""); }}>Clear filters</Button> : <Button variant="primary" onClick={() => { setEditItem(null); setModalOpen(true); }}><Plus /> Add your first evidence item</Button>}
                />
              </Card>
            ) : (
              <>
                <div className="stack-sm">
                  {shownItems.map((item: any) => (
                    <div key={item.id} className="card" style={{ padding: "13px 15px", borderRadius: 14 }}>
                      <div className="between" style={{ alignItems: "flex-start" }}>
                        <div className="row" style={{ gap: 6 }}>
                          <Badge tone="indigo">{item.category_label}</Badge>
                          <Badge tone={VERIFY_TONES[item.verification_status] || "neutral"}>{item.verification_label}</Badge>
                          <Badge tone={SOURCE_TONES[item.source_type] || "neutral"}>{item.source_type === "resume" ? "Resume (active version)" : item.source_type === "discovery" ? "Discovery (approved)" : "Manual entry"}</Badge>
                        </div>
                        <div className="row" style={{ gap: 4 }}>
                          <Button size="sm" variant="ghost" onClick={() => { setEditItem(item); setModalOpen(true); }} title="Edit evidence"><Pencil /></Button>
                          <Button size="sm" variant="ghost" onClick={() => deleteEvidence(item)} title="Delete evidence"><Trash2 /></Button>
                        </div>
                      </div>
                      {item.title && <div className="strong small mt-2" style={{ fontSize: 13.2 }}>{item.title}</div>}
                      <div className="mt-1" style={{ fontSize: 13.6, lineHeight: 1.55 }}>{item.statement}</div>
                      <div className="row mt-2" style={{ gap: 5 }}>
                        {item.metrics_text && <Badge tone="green"><Sparkles size={11} /> {item.metrics_text}</Badge>}
                        {(item.skills || []).slice(0, 8).map((s: string) => <span className="chip" key={s} style={{ padding: "2px 8px", fontSize: 12 }}>{s}</span>)}
                        {(item.tools || []).slice(0, 6).map((s: string) => <span className="chip" key={s} style={{ padding: "2px 8px", fontSize: 12, background: PALETTE.cyanSoft, borderColor: PALETTE.cyanBorder }}>{s}</span>)}
                      </div>
                      {(item.source_excerpt || item.detail) && (
                        <details style={{ marginTop: 6 }}>
                          <summary className="tiny faint" style={{ cursor: "pointer" }}>Supporting evidence & details</summary>
                          <div className="evidence-box mt-1">
                            {item.detail && <div className="small">{item.detail}</div>}
                            {item.source_excerpt && <div className="tiny muted mt-1">Source excerpt: “{item.source_excerpt}”</div>}
                            <div className="tiny faint mt-1">Confidence {Math.round((item.confidence || 0) * 100)}% · added {timeAgo(item.created_at)}</div>
                          </div>
                        </details>
                      )}
                    </div>
                  ))}
                </div>
                {evidenceItems.length > pageSize && (
                  <div className="center"><Button onClick={() => setPageSize((p) => p + 60)}>Show more ({evidenceItems.length - pageSize} remaining)</Button></div>
                )}
              </>
            )}
          </div>

          <div className="stack-lg" style={{ position: "sticky", top: 84 }}>
            <Card>
              <CardHead title="What is an evidence bank?" icon={<Database size={17} color={PALETTE.indigo600} />} />
              <p className="muted small">A reusable, verified record of your experience statements, projects, achievements, skills, tools, responsibilities and measurable results — each with its evidence and verification status.</p>
              <div className="stack-sm mt-2 small">
                <div className="row-top"><Badge tone="green">Verified</Badge><span className="muted grow">Approved or entered by you. Safe to reuse as evidence anywhere.</span></div>
                <div className="row-top"><Badge tone="teal">Stated on resume</Badge><span className="muted grow">Mirrored from your active master resume version with verbatim excerpts.</span></div>
                <div className="row-top"><Badge tone="violet">Inferred</Badge><span className="muted grow">Derived by taxonomy from your resume text — confirm before treating as a claim.</span></div>
                <div className="row-top"><Badge tone="amber">Needs confirmation</Badge><span className="muted grow">Parsed with incomplete details. Review and edit.</span></div>
              </div>
            </Card>
            <Card>
              <CardHead title="Keep the bank clean" icon={<FileSearch size={17} color={PALETTE.teal} />} />
              <p className="muted small">Resume-sourced items refresh automatically when you change your active resume version or apply Studio revisions. Your approved discovery and manual items are never overwritten — you can edit or remove them here at any time.</p>
              <Button className="mt-2" size="sm" variant="primary" onClick={() => { setTab("discover"); if (!session) loadSessions(); }}><MessageSquareText /> Discover more experience</Button>
            </Card>
          </div>
        </div>
      )}

      <EvidenceModal open={modalOpen} item={editItem} categories={categories.length ? categories : [{ id: "achievement", label: "Achievement" }, { id: "experience", label: "Experience" }, { id: "responsibility", label: "Responsibility" }, { id: "skill", label: "Skill" }, { id: "tool", label: "Tool" }, { id: "project", label: "Project" }]} onClose={() => setModalOpen(false)} onSaved={loadEvidence} />
    </div>
  );
}
