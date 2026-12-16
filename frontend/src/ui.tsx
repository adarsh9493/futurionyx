import React, { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { AlertTriangle, Check, CheckCircle2, Info, RefreshCw, X } from "lucide-react";
import { PALETTE } from "./theme";

export function cx(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(" ");
}

/* ------------------------------------------------------------------ */
/* Toasts                                                              */
/* ------------------------------------------------------------------ */
type ToastKind = "info" | "success" | "error";
type Toast = { id: number; message: string; kind: ToastKind };
type ToastContextValue = { toast: (message: string, kind?: ToastKind) => void };
const ToastContext = createContext<ToastContextValue>({ toast: () => undefined });

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const counter = useRef(0);
  const toast = useCallback((message: string, kind: ToastKind = "info") => {
    const id = ++counter.current;
    setToasts((prev) => [...prev.slice(-3), { id, message, kind }]);
    window.setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 5200);
  }, []);
  const value = useMemo(() => ({ toast }), [toast]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toast-wrap" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={cx("toast", t.kind === "error" && "error", t.kind === "success" && "success")} role={t.kind === "error" ? "alert" : "status"}>
            {t.kind === "error" ? <AlertTriangle /> : t.kind === "success" ? <CheckCircle2 /> : <Info />}
            <span className="grow">{t.message}</span>
            <button className="btn-link" style={{ color: "inherit", opacity: 0.7 }} onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))} aria-label="Dismiss">
              <X size={15} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}

/* ------------------------------------------------------------------ */
/* Async data hook                                                     */
/* ------------------------------------------------------------------ */
export function useAsync<T>(loader: () => Promise<T>, deps: React.DependencyList) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const loaderRef = useRef(loader);
  loaderRef.current = loader;
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    loaderRef.current()
      .then((value) => {
        if (!cancelled) setData(value);
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || "Failed to load data.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, loading, error, reload, setData };
}

/* ------------------------------------------------------------------ */
/* Primitives                                                          */
/* ------------------------------------------------------------------ */
export type Tone = "indigo" | "teal" | "green" | "amber" | "rose" | "violet" | "slate" | "neutral";
const TONE_HEX: Record<string, string> = {
  green: PALETTE.success,
  teal: PALETTE.teal,
  indigo: PALETTE.indigo600,
  violet: PALETTE.indigo500,
  amber: PALETTE.warning,
  rose: PALETTE.error,
  slate: PALETTE.slate400,
  neutral: PALETTE.slate400,
};

export function toneForScore(score: number | null | undefined): Tone {
  if (score == null) return "slate";
  if (score >= 80) return "green";
  if (score >= 65) return "teal";
  if (score >= 50) return "amber";
  return "rose";
}

export function Card({ children, className, pad = true, ...rest }: { children: ReactNode; className?: string; pad?: boolean } & React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cx("card", pad && "card-pad", className)} {...rest}>
      {children}
    </div>
  );
}

export function CardHead({ title, sub, actions, icon }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="card-head">
      <div className="grow">
        <div className="card-title">
          {icon}
          {title}
        </div>
        {sub && <div className="card-sub">{sub}</div>}
      </div>
      {actions && <div className="row">{actions}</div>}
    </div>
  );
}

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "success" | "danger" | "dark";
  size?: "sm" | "md" | "lg";
  loading?: boolean;
  block?: boolean;
};

export function Button({ variant = "secondary", size = "md", loading, block, className, children, disabled, type = "button", ...rest }: ButtonProps) {
  const lightSpinner = variant === "secondary" || variant === "ghost" || variant === "danger";
  return (
    <button type={type} className={cx("btn", `btn-${variant}`, size === "sm" && "btn-sm", size === "lg" && "btn-lg", block && "btn-block", className)} disabled={disabled || loading} aria-busy={loading || undefined} {...rest}>
      {loading && <span className="spinner light" style={lightSpinner ? { borderColor: PALETTE.border, borderTopColor: PALETTE.indigo600 } : undefined} />}
      {children}
    </button>
  );
}

export function Badge({ tone = "neutral", children, dot, className, title }: { tone?: Tone; children: ReactNode; dot?: boolean; className?: string; title?: string }) {
  return (
    <span className={cx("badge", `badge-${tone}`, dot && "badge-dot", className)} title={title}>
      {children}
    </span>
  );
}

export function ProgressBar({ value, tone = "indigo", size, className }: { value: number; tone?: "indigo" | "teal" | "green" | "amber" | "rose"; size?: "thin" | "lg"; className?: string }) {
  const pct = Math.max(0, Math.min(100, value || 0));
  return (
    <div className={cx("progress", tone !== "indigo" && tone, size === "thin" && "thin", size === "lg" && "lg", className)} role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}

export function ScoreRing({ score, size = 112, stroke = 10, label, tone, max = 100 }: { score: number | null | undefined; size?: number; stroke?: number; label?: string; tone?: Tone; max?: number }) {
  const value = score == null ? 0 : Math.max(0, Math.min(max, score));
  const pct = value / max;
  const r = (size - stroke) / 2 - 1;
  const c = 2 * Math.PI * r;
  const color = TONE_HEX[tone || toneForScore(score)] || TONE_HEX.indigo;
  return (
    <div className="score-ring" style={{ width: size, height: size }} role="img" aria-label={`${label || "Score"}: ${score == null ? "not available" : `${Math.round(value * 10) / 10} out of ${max}`}`}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden focusable="false">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={PALETTE.border} strokeWidth={stroke} />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - pct)} style={{ transition: "stroke-dashoffset .8s cubic-bezier(.22,1,.36,1)" }} />
      </svg>
      <div className="score-ring-center">
        <div className="score-ring-value" style={{ fontSize: Math.max(18, size * 0.27) }}>{score == null ? "—" : Math.round(value * 10) / 10}</div>
        {label && <div className="score-ring-label" style={{ fontSize: Math.max(9, size * 0.085) }}>{label}</div>}
      </div>
    </div>
  );
}

export function Loading({ label = "Loading…", compact }: { label?: string; compact?: boolean }) {
  return (
    <div className="loading" style={compact ? { padding: "12px 8px" } : undefined} role="status" aria-live="polite">
      <span className="spinner" aria-hidden />
      <span>{label}</span>
    </div>
  );
}

export function Skeleton({ className, width, height, radius, style }: { className?: string; width?: number | string; height?: number | string; radius?: number | string; style?: React.CSSProperties }) {
  return <div className={cx("skeleton", className)} aria-hidden style={{ width, height, borderRadius: radius, ...style }} />;
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="error-banner" role="alert">
      <AlertTriangle />
      <div className="grow">{message}</div>
      {onRetry && (
        <Button size="sm" variant="secondary" onClick={onRetry}>
          <RefreshCw /> Retry
        </Button>
      )}
    </div>
  );
}

export function EmptyState({ icon, title, description, action }: { icon?: ReactNode; title: string; description?: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty">
      {icon && <div className="empty-icon">{icon}</div>}
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}

export function Callout({ kind = "info", children }: { kind?: "info" | "warn" | "danger" | "success" | "neutral"; children: ReactNode }) {
  const Icon = kind === "warn" || kind === "danger" ? AlertTriangle : kind === "success" ? CheckCircle2 : Info;
  return (
    <div className={cx("callout", `callout-${kind}`)}>
      <Icon />
      <div className="grow">{children}</div>
    </div>
  );
}

export function Modal({ open, title, onClose, children, footer, wide }: { open: boolean; title: ReactNode; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  const titleId = useId();
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = previousOverflow;
    };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={cx("modal", wide && "wide")} role="dialog" aria-modal="true" aria-labelledby={titleId}>
        <div className="modal-head">
          <h3 id={titleId}>{title}</h3>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close dialog">
            <X size={17} />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function Tabs<T extends string>({ tabs, active, onChange }: { tabs: Array<{ id: T; label: string; count?: number; icon?: ReactNode }>; active: T; onChange: (id: T) => void }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} type="button" role="tab" aria-selected={active === t.id} className={cx("tab", active === t.id && "active")} onClick={() => onChange(t.id)}>
          {t.icon}
          {t.label}
          {t.count != null && <span className="tab-count">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Field({ label, hint, error, optional, children, className }: { label?: ReactNode; hint?: ReactNode; error?: string | null; optional?: boolean; children: ReactNode; className?: string }) {
  return (
    <label className={cx("field", className)}>
      {label && (
        <span className="field-label">
          {label}
          {optional && <span className="opt">optional</span>}
        </span>
      )}
      {children}
      {hint && !error && <span className="field-hint">{hint}</span>}
      {error && <span className="field-error">{error}</span>}
    </label>
  );
}

export function ChipsInput({ values, onChange, placeholder = "Type and press Enter", allowComma = true }: { values: string[]; onChange: (values: string[]) => void; placeholder?: string; allowComma?: boolean }) {
  const [draft, setDraft] = useState("");
  const commit = (raw: string) => {
    const pieces = (allowComma ? raw.split(",") : [raw]).map((s) => s.trim()).filter(Boolean);
    if (!pieces.length) return;
    const next = [...values];
    for (const p of pieces) {
      if (!next.some((v) => v.toLowerCase() === p.toLowerCase())) next.push(p);
    }
    onChange(next);
    setDraft("");
  };
  return (
    <div className="input" style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center", padding: "6px 8px", minHeight: 42 }}>
      {values.map((v, i) => (
        <span className="chip" key={`${v}-${i}`}>
          {v}
          <button type="button" onClick={() => onChange(values.filter((_, idx) => idx !== i))} aria-label={`Remove ${v}`}>
            <X />
          </button>
        </span>
      ))}
      <input
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || (allowComma && e.key === ",")) {
            e.preventDefault();
            commit(draft);
          } else if (e.key === "Backspace" && !draft && values.length) {
            onChange(values.slice(0, -1));
          }
        }}
        onBlur={() => commit(draft)}
        placeholder={values.length ? "Add another…" : placeholder}
        style={{ border: "none", outline: "none", flex: 1, minWidth: 130, padding: "3px 4px", background: "transparent", fontSize: 13.4 }}
      />
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Word-level diff                                                     */
/* ------------------------------------------------------------------ */
export type DiffPart = { type: "same" | "add" | "del"; text: string };

export function diffWords(original: string, proposed: string): DiffPart[] {
  const a = (original || "").split(/(\s+)/).filter((t) => t !== "");
  const b = (proposed || "").split(/(\s+)/).filter((t) => t !== "");
  const n = a.length;
  const m = b.length;
  const dp: number[][] = Array.from({ length: n + 1 }, () => new Array(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }
  const parts: DiffPart[] = [];
  const push = (type: DiffPart["type"], text: string) => {
    const last = parts[parts.length - 1];
    if (last && last.type === type) last.text += text;
    else parts.push({ type, text });
  };
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      push("same", a[i]);
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      push("del", a[i]);
      i++;
    } else {
      push("add", b[j]);
      j++;
    }
  }
  while (i < n) push("del", a[i++]);
  while (j < m) push("add", b[j++]);
  return parts.filter((p) => p.text.trim() !== "" || p.type === "same");
}

export function DiffText({ original, proposed }: { original: string; proposed: string }) {
  const parts = useMemo(() => diffWords(original, proposed), [original, proposed]);
  return (
    <span>
      {parts.map((p, idx) =>
        p.type === "same" ? (
          <span key={idx}>{p.text}</span>
        ) : p.type === "add" ? (
          <span key={idx} className="diff-add">
            {p.text}
          </span>
        ) : (
          <span key={idx} className="diff-del">
            {p.text}
          </span>
        )
      )}
    </span>
  );
}
