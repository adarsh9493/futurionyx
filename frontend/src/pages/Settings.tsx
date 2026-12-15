import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  BadgeCheck,
  CheckCircle2,
  Cpu,
  Database,
  Download,
  HardDrive,
  Info,
  KeyRound,
  Lock,
  RefreshCw,
  Save,
  Server,
  ShieldCheck,
  Sparkles,
  Trash2,
  XCircle,
} from "lucide-react";
import { api, errorMessage } from "../api";
import { useApp } from "../App";
import { Badge, Button, Callout, Card, CardHead, ErrorBanner, Field, Loading, Modal, useAsync, useToast } from "../ui";

const PROVIDER_ICONS: Record<string, React.ReactNode> = { builtin: <Cpu />, ollama: <Server />, openai_compatible: <Sparkles /> };

export default function SettingsPage() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const { refreshSettings } = useApp();
  const bundleRes = useAsync(() => api.get("/settings"), []);
  const bundle = bundleRes.data;
  const ai = bundle?.ai;

  const [provider, setProvider] = useState("builtin");
  const [model, setModel] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [clearKey, setClearKey] = useState(false);
  const [consent, setConsent] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteConfirm, setDeleteConfirm] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [initialized, setInitialized] = useState(false);

  useEffect(() => {
    if (!ai || initialized) return;
    setProvider(ai.active_provider);
    setModel(ai.model || (ai.active_provider === "ollama" ? "llama3.2" : ai.active_provider === "openai_compatible" ? "" : ""));
    setBaseUrl(ai.base_url || "");
    setConsent(!!ai.external_ai_consent);
    setInitialized(true);
  }, [ai, initialized]);

  const selectedProvider = useMemo(() => ai?.providers?.find((p: any) => p.id === provider), [ai, provider]);
  const dirty = useMemo(() => {
    if (!ai) return false;
    return provider !== ai.active_provider || (provider !== "builtin" && (model !== (ai.model || "") || baseUrl !== (ai.base_url || ""))) || apiKey.trim().length > 0 || clearKey || consent !== !!ai.external_ai_consent;
  }, [ai, provider, model, baseUrl, apiKey, clearKey, consent]);

  const reloadBundle = async () => {
    bundleRes.reload();
    refreshSettings();
  };

  const saveAi = async () => {
    setSaving(true);
    setError(null);
    setTestResult(null);
    try {
      const payload: any = { provider, external_ai_consent: consent };
      if (provider !== "builtin") {
        payload.model = model.trim();
        payload.base_url = baseUrl.trim();
      }
      if (apiKey.trim()) payload.api_key = apiKey.trim();
      if (clearKey) payload.clear_api_key = true;
      await api.put("/settings/ai", payload);
      setApiKey("");
      setClearKey(false);
      toast("AI provider settings saved.", "success");
      await reloadBundle();
    } catch (err) {
      setError(errorMessage(err));
      toast(errorMessage(err), "error");
    } finally {
      setSaving(false);
    }
  };

  const testConnection = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.post("/settings/ai/test", {});
      setTestResult(res);
      toast(res.ok ? "Connection successful." : "Connection failed — see details below.", res.ok ? "success" : "error");
    } catch (err) {
      setTestResult({ ok: false, message: errorMessage(err) });
    } finally {
      setTesting(false);
    }
  };

  const exportData = async () => {
    setExporting(true);
    try {
      const filename = await api.download("/settings/export", "futurionyx-export.json");
      toast(`Exported ${filename}. It contains your personal career data — store it securely.`, "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setExporting(false);
    }
  };

  const deleteAll = async () => {
    if (deleteConfirm !== "DELETE") return;
    setDeleting(true);
    try {
      await api.post("/settings/delete-data", { confirm: deleteConfirm });
      toast("All Futurionyx data was deleted from this machine.", "success");
      setDeleteOpen(false);
      setDeleteConfirm("");
      setInitialized(false);
      await reloadBundle();
      navigate("/");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setDeleting(false);
    }
  };

  if (bundleRes.loading && !bundle) return <Loading label="Loading settings…" />;
  if (bundleRes.error && !bundle) return <ErrorBanner message={bundleRes.error} onRetry={bundleRes.reload} />;
  if (!bundle || !ai) return null;

  const storage = bundle.storage;
  const privacy = bundle.privacy;
  const app = bundle.app;
  const brand = bundle.brand;

  return (
    <div className="stack-lg">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="page-eyebrow"><Cpu size={13} /> Settings</div>
          <h1 className="page-title">AI provider, privacy and your data</h1>
          <p className="page-sub">Futurionyx works fully on this machine with the free built-in engine. Connect Ollama or your own OpenAI-compatible credentials only if you want generative AI assistance — you stay in control of consent, cost and data.</p>
        </div>
      </div>

      {/* Active engine status */}
      <Card style={{ background: "linear-gradient(135deg,#f7f7ff,#f1f9ff)", borderColor: "#dfe3fb" }}>
        <div className="between">
          <div className="row" style={{ gap: 12 }}>
            <div className={`stat-icon ${ai.is_external_active ? "tone-amber" : ai.uses_llm ? "tone-teal" : "tone-indigo"}`}>{PROVIDER_ICONS[ai.active_provider] || <Cpu />}</div>
            <div>
              <div className="tiny faint" style={{ fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Active AI provider</div>
              <div className="strong" style={{ fontSize: 17, fontFamily: "var(--font-display)" }}>{ai.active_label}{ai.model ? ` · ${ai.model}` : ""}</div>
              <div className="row mt-1" style={{ gap: 6 }}>
                {!ai.uses_llm && <Badge tone="green"><ShieldCheck size={11} /> Free · local · deterministic</Badge>}
                {ai.uses_llm && !ai.is_external_active && <Badge tone="teal"><Server size={11} /> Local LLM · no API cost</Badge>}
                {ai.is_external_active && <Badge tone="amber"><Sparkles size={11} /> External API · may cost money</Badge>}
                {ai.is_external_active && (ai.external_ai_consent ? <Badge tone="green">Consent granted</Badge> : <Badge tone="rose">Consent not granted</Badge>)}
                {ai.is_external_active && !ai.api_key_set && <Badge tone="rose">API key missing</Badge>}
              </div>
            </div>
          </div>
          <Button onClick={reloadBundle}><RefreshCw /> Refresh status</Button>
        </div>
        {ai.warnings?.length > 0 && (
          <div className="stack-sm mt-3">
            {ai.warnings.map((w: string, i: number) => <Callout kind="warn" key={i}><AlertTriangle size={15} /><div>{w}</div></Callout>)}
          </div>
        )}
      </Card>

      <div className="grid grid-2-1" style={{ alignItems: "start" }}>
        <div className="stack-lg" style={{ minWidth: 0 }}>
          {/* Provider selection */}
          <Card>
            <CardHead title="AI provider" sub="Pick how generative tasks are handled. Analysis (parsing, scoring, matching, gap analysis, roadmaps) always uses the deterministic engine." icon={<Cpu size={17} color="#5b5bf0" />} />
            <div className="stack-sm">
              {ai.providers.map((p: any) => {
                const active = provider === p.id;
                return (
                  <button key={p.id} type="button" onClick={() => { setProvider(p.id); setTestResult(null); setError(null); }} className="resume-card" style={{ textAlign: "left", width: "100%", cursor: "pointer", borderColor: active ? "#8b8cf6" : undefined, background: active ? "linear-gradient(180deg,#fbfbff,#f4f4ff)" : "#fff", boxShadow: active ? "0 0 0 3px rgba(99,102,241,.1)" : undefined }}>
                    <div className="row-top" style={{ gap: 12 }}>
                      <div className={`stat-icon ${p.id === "builtin" ? "tone-indigo" : p.id === "ollama" ? "tone-teal" : "tone-amber"}`} style={{ width: 38, height: 38, borderRadius: 12 }}>{PROVIDER_ICONS[p.id] || <Cpu />}</div>
                      <div className="grow">
                        <div className="between" style={{ alignItems: "flex-start" }}>
                          <div>
                            <div className="strong" style={{ fontSize: 14.2 }}>{p.label} {ai.active_provider === p.id && <span className="tiny" style={{ color: "#4338ca", fontWeight: 600 }}>· currently active</span>}</div>
                          </div>
                          <div className="row" style={{ gap: 5 }}>
                            <Badge tone={p.is_local ? "green" : "amber"}>{p.is_local ? "Runs locally" : "Sends data externally"}</Badge>
                            <Badge tone={p.may_cost_money ? "amber" : "green"}>{p.may_cost_money ? "May cost money" : "Free"}</Badge>
                            <Badge tone={p.requires_api_key ? "violet" : "neutral"}>{p.requires_api_key ? "Your API key" : "No key needed"}</Badge>
                          </div>
                        </div>
                        <div className="small muted mt-1">{p.description}</div>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Provider fields */}
            <div className="mt-3" style={{ borderTop: "1px dashed var(--border)", paddingTop: 16 }}>
              {provider === "builtin" && (
                <Callout kind="success">
                  <strong>Nothing to configure.</strong> The built-in engine runs locally, costs nothing and makes no external calls. It handles every feature with deterministic logic and clearly labelled suggestions.
                </Callout>
              )}
              {provider === "ollama" && (
                <div className="stack">
                  <Callout kind="info">
                    <strong>Run open models locally.</strong> Install Ollama from <a className="btn-link" href="https://ollama.com" target="_blank" rel="noreferrer noopener">ollama.com</a>, then pull a model such as <span className="kbd">ollama pull llama3.2</span> or <span className="kbd">ollama pull qwen2.5</span>. Your resume text goes only to the Ollama URL below (localhost by default) — no API key, no per-token cost.
                  </Callout>
                  <div className="form-grid">
                    <Field label="Model name" hint="Must match an installed Ollama model, e.g. llama3.2, qwen2.5, mistral.">
                      <input className="input" value={model} onChange={(e) => setModel(e.target.value)} placeholder="llama3.2" />
                    </Field>
                    <Field label="Ollama base URL" hint="Default: http://localhost:11434">
                      <input className="input" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="http://localhost:11434" />
                    </Field>
                  </div>
                </div>
              )}
              {provider === "openai_compatible" && (
                <div className="stack">
                  <Callout kind="warn">
                    <strong>Third-party API — may cost money.</strong> Requests go to the endpoint below with your key, and that provider may charge your account. Futurionyx never calls it silently: generative actions require the consent below, and API keys are never shown again or written to logs.
                  </Callout>
                  <div className="form-grid">
                    <Field label="Base URL" hint="OpenAI: https://api.openai.com/v1 · OpenRouter: https://openrouter.ai/api/v1 · Groq, Together, LM Studio, vLLM etc. also work.">
                      <input className="input" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="https://api.openai.com/v1" />
                    </Field>
                    <Field label="Model" hint="The exact model identifier your provider expects, e.g. gpt-4o-mini or a free-tier model.">
                      <input className="input" value={model} onChange={(e) => setModel(e.target.value)} placeholder="gpt-4o-mini" />
                    </Field>
                    <Field label="API key" className="span-2" hint={ai.api_key_set ? `A key is already configured (${ai.api_key_source === "environment" ? "from environment variable" : "stored locally"}${ai.api_key_last4 ? `, ending ••••${ai.api_key_last4}` : ""}). Leave blank to keep it.` : "Paste your key — stored only in your local Futurionyx database."}>
                      <div className="row" style={{ gap: 8, flexWrap: "nowrap" }}>
                        <div style={{ position: "relative", flex: 1 }}>
                          <KeyRound size={15} style={{ position: "absolute", left: 11, top: 12, color: "#8a93ad" }} />
                          <input className="input" style={{ paddingLeft: 32 }} type="password" autoComplete="off" value={apiKey} onChange={(e) => { setApiKey(e.target.value); if (e.target.value) setClearKey(false); }} placeholder={ai.api_key_set ? `•••••••• (configured${ai.api_key_last4 ? ", ends " + ai.api_key_last4 : ""})` : "sk-…"} />
                        </div>
                        {ai.api_key_set && (
                          <Button type="button" size="sm" variant={clearKey ? "danger" : "secondary"} onClick={() => { setClearKey(!clearKey); if (!clearKey) setApiKey(""); }}>{clearKey ? "Will be cleared" : "Clear stored key"}</Button>
                        )}
                      </div>
                    </Field>
                  </div>
                </div>
              )}

              {provider === "openai_compatible" && (
                <label className="row mt-3" style={{ alignItems: "flex-start", gap: 10, padding: "11px 13px", border: `1px solid ${consent ? "#a7e3c8" : "#fde3b5"}`, borderRadius: 13, background: consent ? "#f2fbf7" : "#fffaf0", cursor: "pointer" }}>
                  <input type="checkbox" className="checkbox" style={{ marginTop: 2 }} checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                  <div>
                    <div className="strong small">Allow external AI processing (explicit consent)</div>
                    <div className="small muted mt-1">When enabled, the generative actions you trigger (Resume Studio summary/bullet rewrites, industry insight, structuring your discovery answers) send the relevant resume, profile, evidence or answer text to the provider above. Without consent, those features automatically use the built-in deterministic engine and no external request is made.</div>
                  </div>
                </label>
              )}

              {error && <div className="mt-2"><ErrorBanner message={error} /></div>}

              <div className="row mt-3">
                <Button variant="primary" onClick={saveAi} loading={saving} disabled={!dirty}><Save /> Save AI settings</Button>
                <Button onClick={testConnection} loading={testing}><RefreshCw /> Test connection</Button>
                {dirty && <span className="tiny faint">You have unsaved AI setting changes.</span>}
              </div>

              {testResult && (
                <div className={`callout callout-${testResult.ok ? "success" : "danger"} mt-3`}>
                  {testResult.ok ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
                  <div>
                    <div className="strong small">{testResult.ok ? "Connection test passed" : "Connection test failed"}{testResult.latency_ms != null ? ` · ${testResult.latency_ms} ms` : ""}</div>
                    <div className="small mt-1">{testResult.message}</div>
                    {testResult.cost_notice && <div className="tiny mt-1">{testResult.cost_notice}</div>}
                    {provider === "builtin" && <div className="tiny mt-1">No network request is made for the built-in engine.</div>}
                  </div>
                </div>
              )}
            </div>
          </Card>

          {/* How AI is used */}
          <Card>
            <CardHead title="What uses AI — and what never does" sub="Deterministic code for anything that does not need generative AI." icon={<BadgeCheck size={17} color="#0d9488" />} />
            <div className="grid grid-2" style={{ gap: 12 }}>
              <div className="evidence-box" style={{ background: "#fff" }}>
                <div className="ev-label"><ShieldCheck size={11} /> Always deterministic (no LLM)</div>
                <ul className="small muted" style={{ paddingLeft: 16 }}>
                  <li>Document parsing, validation and secure file handling</li>
                  <li>Structured resume extraction, evidence tagging and skill inference</li>
                  <li>Resume quality scoring and findings</li>
                  <li>Job description parsing and the 8-dimension compatibility analysis</li>
                  <li>Skills gap analysis, transferable bridges and roadmap rules</li>
                  <li>Built-in summary and bullet rewrites, numeric grounding checks</li>
                  <li>Job-board searches (only when you click search)</li>
                </ul>
              </div>
              <div className="evidence-box" style={{ background: "#fff" }}>
                <div className="ev-label"><Sparkles size={11} /> Uses the configured LLM only when you trigger it</div>
                <ul className="small muted" style={{ paddingLeft: 16 }}>
                  <li>Resume Studio: richer summary and bullet rewrites (still grounding-checked — fabricated numbers/entities are rejected)</li>
                  <li>Industry Intelligence: generate insight for an industry</li>
                  <li>Experience Discovery: structuring your own answer into proposals (statements stay your words)</li>
                  <li>Nothing runs in the background. No feature calls an LLM unless you click its action.</li>
                  <li>With the built-in engine selected, these features use deterministic logic instead — fully offline.</li>
                </ul>
              </div>
            </div>
            <div className="stack-sm mt-3">
              {ai.notes?.map((n: string, i: number) => <div className="tiny muted" key={i}>• {n}</div>)}
            </div>
          </Card>

          {/* Data & privacy */}
          <Card>
            <CardHead title="Privacy & data" sub="Resumes and career information are sensitive personal data." icon={<Lock size={17} color="#5b5bf0" />} />
            <div className="grid grid-2" style={{ gap: 12 }}>
              <div className="stack-sm">
                {privacy.statements.map((s: string, i: number) => (
                  <div key={i} className="row-top" style={{ gap: 8 }}><ShieldCheck size={15} color="#0d9488" style={{ marginTop: 2, flex: "none" }} /><span className="small muted">{s}</span></div>
                ))}
              </div>
              <div className="evidence-box" style={{ background: "#fff" }}>
                <div className="ev-label"><HardDrive size={11} /> Local storage overview</div>
                <dl className="kv small" style={{ gridTemplateColumns: "150px minmax(0,1fr)" }}>
                  <dt>Data directory</dt><dd className="mono break" style={{ fontSize: 11.5 }}>{privacy.data_dir}</dd>
                  <dt>Auth mode</dt><dd>{privacy.auth_mode === "local" ? "Local single-user (multi-user ready data model)" : privacy.auth_mode}</dd>
                  <dt>Upload limit</dt><dd>{privacy.max_upload_mb} MB per resume</dd>
                  <dt>Resumes / versions</dt><dd>{storage.counts.resumes} / {storage.counts.resume_versions}</dd>
                  <dt>Evidence items</dt><dd>{storage.counts.evidence_items}</dd>
                  <dt>Jobs / matches</dt><dd>{storage.counts.jobs} / {storage.counts.job_matches}</dd>
                  <dt>Discovery sessions</dt><dd>{storage.counts.discovery_sessions}</dd>
                  <dt>Roadmaps</dt><dd>{storage.counts.roadmaps}</dd>
                  <dt>Uploaded files</dt><dd>{(storage.upload_bytes / 1024).toFixed(1)} KB</dd>
                </dl>
              </div>
            </div>
            <hr className="hr-soft" />
            <div className="between">
              <div>
                <div className="strong small">Export your data</div>
                <div className="muted small">Download a JSON bundle of your profile, resumes, evidence, jobs, matches, analyses, roadmaps, discovery history and change sets. API keys are excluded.</div>
              </div>
              <Button onClick={exportData} loading={exporting}><Download /> Export JSON</Button>
            </div>
          </Card>
        </div>

        {/* Right rail */}
        <div className="stack-lg" style={{ position: "sticky", top: 84 }}>
          <Card>
            <CardHead title="About this product" icon={<Info size={17} color="#5b5bf0" />} />
            <div style={{ fontFamily: "var(--font-display)", fontWeight: 800, fontSize: 22 }} className="text-gradient">{app.name}</div>
            <div className="strong small" style={{ marginTop: 2 }}>{app.tagline}</div>
            <div className="muted small mt-1">{app.category} · v{app.version}</div>
            <p className="small muted mt-2">{brand.positioning}</p>
            <div className="callout callout-neutral mt-2 tiny"><Info size={14} /><div>{brand.legal_note}</div></div>
            <div className="callout callout-neutral mt-2 tiny"><Info size={14} /><div>{brand.score_disclaimer}</div></div>
          </Card>

          <Card>
            <CardHead title="Connect a local model (optional)" icon={<Server size={17} color="#0d9488" />} />
            <div className="stack-sm small muted">
              <div>1. Install Ollama and pull a model: <span className="kbd">ollama pull llama3.2</span></div>
              <div>2. Select <strong>Ollama (local models)</strong> above, keep the base URL <span className="kbd">http://localhost:11434</span> and click <strong>Test connection</strong>.</div>
              <div>3. Save. Future Studio, insight and discovery actions will use your local model with no API cost.</div>
              <div>Prefer a hosted model? Choose <strong>OpenAI-compatible API</strong> and provide your own key — remember to grant consent.</div>
            </div>
          </Card>

          <Card style={{ borderColor: "#fecdd3", background: "linear-gradient(180deg,#fffafa,#fff)" }}>
            <CardHead title="Danger zone" sub="Irreversible actions" icon={<AlertTriangle size={17} color="#e11d48" />} />
            <p className="muted small">Deleting your data permanently removes your profile, resumes, uploaded files, evidence bank, jobs, matches, analyses, roadmaps, discovery history, change sets, activity log and AI settings from this machine.</p>
            <Button className="mt-2" variant="danger" onClick={() => { setDeleteConfirm(""); setDeleteOpen(true); }}><Trash2 /> Delete all my data</Button>
          </Card>
        </div>
      </div>

      <Modal
        open={deleteOpen}
        title="Delete all Futurionyx data?"
        onClose={() => !deleting && setDeleteOpen(false)}
        footer={
          <>
            <Button onClick={() => setDeleteOpen(false)} disabled={deleting}>Cancel</Button>
            <Button variant="danger" onClick={deleteAll} loading={deleting} disabled={deleteConfirm !== "DELETE"}><Trash2 /> Permanently delete everything</Button>
          </>
        }
      >
        <div className="stack">
          <Callout kind="danger"><AlertTriangle size={15} /><div>This cannot be undone. Your profile, resumes and uploaded files, evidence, jobs, matches, roadmaps, discovery conversations, Studio change sets and settings will all be erased. Consider exporting your data first.</div></Callout>
          <Field label="Type DELETE to confirm">
            <input className="input" value={deleteConfirm} onChange={(e) => setDeleteConfirm(e.target.value)} placeholder="DELETE" autoComplete="off" />
          </Field>
        </div>
      </Modal>
    </div>
  );
}
