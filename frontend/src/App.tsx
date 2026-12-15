import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { BrowserRouter, NavLink, Route, Routes, useLocation } from "react-router-dom";
import {
  Building2,
  Cpu,
  FileText,
  LayoutDashboard,
  ListChecks,
  Map as MapIcon,
  Menu,
  MessageSquareText,
  Settings as SettingsIcon,
  ShieldCheck,
  Sparkles,
  Target,
  UserRound,
  X,
} from "lucide-react";
import { api } from "./api";
import { ToastProvider, cx } from "./ui";
import Dashboard from "./pages/Dashboard";
import ProfilePage from "./pages/Profile";
import ResumeIntelligence from "./pages/ResumeIntelligence";
import IndustryIntelligence from "./pages/IndustryIntelligence";
import ExperienceDiscovery from "./pages/ExperienceDiscovery";
import JobMatching from "./pages/JobMatching";
import SkillsGap from "./pages/SkillsGap";
import CareerPlanner from "./pages/CareerPlanner";
import ResumeStudio from "./pages/ResumeStudio";
import SettingsPage from "./pages/Settings";

type AppContextValue = {
  settings: any | null;
  refreshSettings: () => void;
  brand: any;
};
const AppContext = createContext<AppContextValue>({ settings: null, refreshSettings: () => undefined, brand: null });
export function useApp() {
  return useContext(AppContext);
}

const NAV: Array<{ to: string; label: string; icon: React.ReactNode; group: string; end?: boolean }> = [
  { to: "/", label: "Dashboard", icon: <LayoutDashboard />, group: "Overview", end: true },
  { to: "/profile", label: "My Profile", icon: <UserRound />, group: "Overview" },
  { to: "/resume", label: "Resume Intelligence", icon: <FileText />, group: "Understand" },
  { to: "/discovery", label: "Experience Discovery", icon: <MessageSquareText />, group: "Understand" },
  { to: "/industry", label: "Industry Intelligence", icon: <Building2 />, group: "Explore" },
  { to: "/jobs", label: "Job Matching", icon: <Target />, group: "Explore" },
  { to: "/gaps", label: "Skills Gap Analysis", icon: <ListChecks />, group: "Evolve" },
  { to: "/planner", label: "Career Transition Planner", icon: <MapIcon />, group: "Evolve" },
  { to: "/studio", label: "Resume Studio", icon: <Sparkles />, group: "Evolve" },
  { to: "/settings", label: "Settings", icon: <SettingsIcon />, group: "System" },
];

function Layout() {
  const location = useLocation();
  const [open, setOpen] = useState(false);
  const [settings, setSettings] = useState<any | null>(null);
  const [brand, setBrand] = useState<any | null>(null);

  const refreshSettings = useCallback(() => {
    api.get("/settings").then(setSettings).catch(() => undefined);
  }, []);

  useEffect(() => {
    api.get("/branding").then(setBrand).catch(() => undefined);
  }, []);
  useEffect(() => {
    refreshSettings();
    setOpen(false);
  }, [location.pathname, refreshSettings]);

  // Close the mobile navigation drawer with Escape.
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const brandName = brand?.name || "Futurionyx";
  const tagline = brand?.tagline || "Your experience. Your next evolution.";
  const ai = settings?.ai;
  const current = useMemo(() => {
    if (location.pathname === "/") return "Dashboard";
    return NAV.find((n) => n.to !== "/" && location.pathname.startsWith(n.to))?.label || "Futurionyx";
  }, [location.pathname]);

  // Keep the browser tab title in sync with the active section.
  useEffect(() => {
    document.title = `${current} · ${brandName} — ${tagline}`;
  }, [current, brandName, tagline]);

  const ctx = useMemo<AppContextValue>(() => ({ settings, refreshSettings, brand }), [settings, refreshSettings, brand]);
  const groups = Array.from(new Set(NAV.map((n) => n.group)));

  return (
    <AppContext.Provider value={ctx}>
      <div className="app-shell">
        <a className="skip-link" href="#main-content">Skip to main content</a>
        <div className={cx("sidebar-backdrop", open && "open")} onClick={() => setOpen(false)} aria-hidden />
        <aside className={cx("sidebar", open && "open")} aria-label="Futurionyx navigation">
          <div className="brand">
            <div className="brand-mark" aria-hidden>F</div>
            <div>
              <div className="brand-name">{brandName}</div>
              <div className="brand-tag">{tagline}</div>
            </div>
            <button
              type="button"
              className="icon-btn mobile-only sidebar-close"
              onClick={() => setOpen(false)}
              aria-label="Close navigation"
            >
              <X size={17} />
            </button>
          </div>
          <nav aria-label="Primary">
            {groups.map((group) => (
              <React.Fragment key={group}>
                <div className="nav-label">{group}</div>
                {NAV.filter((n) => n.group === group).map((item) => (
                  <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => cx("nav-item", isActive && "active")}>
                    {item.icon}
                    <span>{item.label}</span>
                  </NavLink>
                ))}
              </React.Fragment>
            ))}
          </nav>
          <div className="sidebar-foot">
            <div className="engine-card">
              <div className="engine-name">
                <span className={cx("engine-dot", ai?.is_external_active && "external")} aria-hidden />
                {ai?.active_label || "Futurionyx Built-in Engine"}
              </div>
              <div style={{ marginTop: 5 }}>
                {ai?.model ? <>Model: {ai.model}</> : ai?.uses_llm ? "No model selected" : "Free · local · deterministic"}
                {ai?.is_external_active && !ai?.external_ai_consent ? " · consent needed" : ""}
              </div>
              <NavLink to="/settings">Configure AI engine →</NavLink>
            </div>
          </div>
        </aside>

        <div className="main">
          <header className="topbar">
            <div className="topbar-left">
              <button type="button" className="icon-btn mobile-only" onClick={() => setOpen(true)} aria-label="Open navigation">
                <Menu size={18} />
              </button>
              <div className="topbar-crumb" aria-label="Breadcrumb">
                <span>{brandName}</span>
                <span aria-hidden>/</span>
                <strong>{current}</strong>
              </div>
            </div>
            <div className="topbar-right">
              <span className="top-chip hide-sm" title="All processing happens on this machine unless you configure an AI provider or run a job search.">
                <span className="dot-live" aria-hidden />
                Local-first
              </span>
              <NavLink to="/settings" className="top-chip" title="Active AI provider — click to configure">
                <Cpu aria-hidden />
                <span style={{ overflow: "hidden", textOverflow: "ellipsis" }}>{ai?.active_label || "Built-in engine"}</span>
                {ai?.model ? <span className="chip-model">· {ai.model}</span> : null}
              </NavLink>
            </div>
          </header>
          <main className="content" id="main-content" tabIndex={-1}>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/profile" element={<ProfilePage />} />
              <Route path="/resume" element={<ResumeIntelligence />} />
              <Route path="/industry" element={<IndustryIntelligence />} />
              <Route path="/discovery" element={<ExperienceDiscovery />} />
              <Route path="/jobs" element={<JobMatching />} />
              <Route path="/gaps" element={<SkillsGap />} />
              <Route path="/planner" element={<CareerPlanner />} />
              <Route path="/studio" element={<ResumeStudio />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route
                path="*"
                element={
                  <div className="card card-pad center" style={{ padding: 48 }}>
                    <h2 style={{ fontSize: 22 }}>Page not found</h2>
                    <p className="muted mt-1">The page you are looking for does not exist. Use the navigation to continue.</p>
                  </div>
                }
              />
            </Routes>
          </main>
        </div>
      </div>
    </AppContext.Provider>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <Layout />
      </ToastProvider>
    </BrowserRouter>
  );
}
