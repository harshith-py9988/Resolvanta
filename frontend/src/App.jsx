"use client";

import React, { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import {
  Activity,
  ArrowLeft,
  BarChart3,
  Bell,
  BookOpen,
  ChevronRight,
  Compass,
  Layers,
  LayoutDashboard,
  LogOut,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  RotateCcw,
  Search,
  Shield,
  Sun,
  Ticket,
} from "lucide-react";
import { apiRequest } from "./api";
import BrandLogo from "./components/BrandLogo";
import FloatingResolveAi from "./components/FloatingResolveAi";
import PublicLayout from "./components/PublicLayout";
import { useTheme } from "./components/ThemeProvider";
import WhatsNewModal from "./components/WhatsNewModal";
import releasesData from "./data/releases.json";
import AboutPage from "./views/AboutPage";
import FaqPage from "./views/FaqPage";
import HomePage from "./views/HomePage";
import KnowledgeBasePage from "./views/KnowledgeBasePage";
import ReleaseNotesPage from "./views/ReleaseNotesPage";
import { navigate, registerNextRouter, usePathname } from "./router";

const AdminPage = dynamic(() => import("./views/AdminPage"), { loading: () => <div className="card">Loading Security &amp; Admin...</div> });
const AnalyticsPage = dynamic(() => import("./views/AnalyticsPage"), { loading: () => <div className="card">Loading Service Analytics...</div> });
const DashboardPage = dynamic(() => import("./views/DashboardPage"), { loading: () => <div className="card">Loading Operations Command Center...</div> });
const DiagnosticsPage = dynamic(() => import("./views/DiagnosticsPage"), { loading: () => <div className="card">Loading Diagnostics Center...</div> });
const IncidentsPage = dynamic(() => import("./views/IncidentsPage"), { loading: () => <div className="card">Loading Incidents...</div> });
const ServiceOpsPage = dynamic(() => import("./views/ServiceOpsPage"), { loading: () => <div className="card">Loading Service Ops...</div> });
const WorkspaceVerifyPage = dynamic(() => import("./views/WorkspaceVerifyPage"), { loading: () => <div className="login-wrapper" style={{ color: "var(--cloud-white)" }}>Loading Secure Verification...</div> });

const DISMISSED_VERSION_KEY = "resolvedesk_dismissed_version";

export default function App() {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [showWhatsNew, setShowWhatsNew] = useState(false);
  const [aiOpen, setAiOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [showSearch, setShowSearch] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [showNotifs, setShowNotifs] = useState(false);
  const [showTour, setShowTour] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [toastMsg, setToastMsg] = useState("");

  const latestRelease = releasesData.releases[0];
  const [hasUnreadUpdate, setHasUnreadUpdate] = useState(false);

  useEffect(() => {
    registerNextRouter((to) => router.push(to));
  }, [router]);

  useEffect(() => {
    setHasUnreadUpdate(localStorage.getItem(DISMISSED_VERSION_KEY) !== releasesData.currentVersion);
  }, []);

  const { theme, toggleTheme } = useTheme();

  useEffect(() => {
    const titles = {
      "/": "Resolvanta — IT Help Desk, Ticketing Queues & Live Diagnostics",
      "/knowledge-base": "Resolvanta — Knowledge Base",
      "/faq": "Resolvanta — FAQ",
      "/changelog": "Resolvanta — What's New",
      "/about": "Resolvanta — About Resolvanta",
      "/workspace": "Resolvanta — Workspace Dashboard",
      "/workspace/incidents": "Resolvanta — Incident Management",
      "/workspace/diagnostics": "Resolvanta — Diagnostics Center",
      "/workspace/ops": "Resolvanta — Service Operations",
      "/workspace/analytics": "Resolvanta — Service Analytics",
    };
    document.title = titles[pathname] || "Resolvanta — IT Service Desk";
  }, [pathname]);

  useEffect(() => {
    apiRequest("/api/auth/me")
      .catch(() => apiRequest("/api/guest/session"))
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setCheckingAuth(false));
  }, []);

  async function handleLaunchWorkspace(targetPath = "/workspace") {
    navigate(targetPath);
  }

  // Protected /workspace* routes require Turnstile-verified guest session when !user; never auto-bypass.

  useEffect(() => {
    if (!user || !pathname.startsWith("/workspace")) return;
    apiRequest("/api/operations/notifications").then(setNotifications).catch(() => {});
  }, [user, pathname]);

  useEffect(() => {
    function onKeyDown(e) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && pathname.startsWith("/workspace")) {
        e.preventDefault();
        setShowSearch((v) => !v);
      }
      if (e.key === "Escape") {
        setShowSearch(false);
        setShowNotifs(false);
        setShowTour(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [pathname]);

  async function handleGlobalSearch(val) {
    setSearchQuery(val);
    if (val.trim().length < 2) {
      setSearchResults([]);
      return;
    }
    try {
      const res = await apiRequest(`/api/operations/search?q=${encodeURIComponent(val.trim())}`);
      setSearchResults(res.results || []);
    } catch {
      setSearchResults([]);
    }
  }

  async function handleMarkAllRead() {
    try {
      await apiRequest("/api/operations/notifications/read-all", { method: "POST" });
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setToastMsg("All notifications marked as read.");
      setTimeout(() => setToastMsg(""), 2600);
    } catch {
      // ignore
    }
  }

  function dismissWhatsNew() {
    localStorage.setItem(DISMISSED_VERSION_KEY, releasesData.currentVersion);
    setHasUnreadUpdate(false);
    setShowWhatsNew(false);
  }

  function exploreWhatsNew() {
    dismissWhatsNew();
    navigate("/changelog");
  }

  async function handleLogout() {
    try {
      const path = user?.mode === "guest" ? "/api/guest/logout" : "/api/auth/logout";
      await apiRequest(path, { method: "POST" });
    } catch {
      window.alert("Sign-out could not be confirmed. Check your connection and retry.");
      return;
    }
    setAiOpen(false);
    setUser(null);
    navigate("/");
  }

  const isWorkspaceRoute = pathname.startsWith("/workspace");

  async function handleResetGuestWorkspace() {
    if (!window.confirm("Reset your anonymous guest workspace back to initial sample incidents?")) return;
    await apiRequest("/api/guest/reset", { method: "POST" }).catch(() => {});
    window.location.reload();
  }

  let content = null;

  if (isWorkspaceRoute) {
    if (checkingAuth) {
      content = (
        <div className="login-wrapper" style={{ color: "var(--cloud-white)" }}>
          Checking workspace session...
        </div>
      );
    } else if (!user) {
      content = <WorkspaceVerifyPage targetPath={pathname} onVerified={(guest) => setUser(guest)} />;
    } else {
      const isGuest = user.mode === "guest";
      const navGroups = [
        {
          label: "Overview",
          items: [{ path: "/workspace", label: "Dashboard", icon: LayoutDashboard }],
        },
        {
          label: "Operations",
          items: [
            { path: "/workspace/incidents", label: "Incidents", icon: Ticket },
            { path: "/workspace/diagnostics", label: "Diagnostics", icon: Activity },
            { path: "/workspace/ops", label: "Service Ops", icon: Layers },
          ],
        },
        {
          label: "Intelligence",
          items: [
            { path: "/knowledge-base", label: "Knowledge Base", icon: BookOpen },
            ...(isGuest || user.role === "Support Engineer" || user.role === "Administrator"
              ? [{ path: "/workspace/analytics", label: "Analytics", icon: BarChart3 }]
              : []),
            ...(!isGuest && user.role === "Administrator"
              ? [{ path: "/workspace/admin", label: "Security & Admin", icon: Shield }]
              : []),
          ],
        },
      ];
      const allNavItems = navGroups.flatMap((g) => g.items.map((item) => ({ ...item, group: g.label })));
      const activeNav = allNavItems.find((n) => n.path === pathname);
      const activeTitle = activeNav?.label || "Workspace";
      const activeGroup = activeNav?.group || "Overview";

      content = (
        <div className="app-shell">
          <aside className={`sidebar ${sidebarCollapsed ? "collapsed" : ""}`} aria-label="Workspace navigation">
            <div className="brand" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
              <button
                  className="sidebar-home"
                  type="button"
                  onClick={() => navigate("/")}
                  style={{ background: "none", border: "none", padding: 0, cursor: "pointer" }}
                  aria-label="Resolvanta Public Homepage"
                  title="Return to Public Homepage"
                >
                  <BrandLogo variant="wordmark" dark />
                </button>
              <button
                type="button"
                className="nav-btn"
                style={{ width: "auto", padding: 6 }}
                onClick={() => setSidebarCollapsed((v) => !v)}
                aria-expanded={!sidebarCollapsed}
                aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
                title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              >
                {sidebarCollapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
              </button>
            </div>

            <nav className="nav-list">
              {navGroups.map((group) => (
                <div key={group.label}>
                  <div className="nav-group-label">{group.label}</div>
                  {group.items.map((item) => {
                    const Icon = item.icon;
                    return (
                      <button
                        key={item.path}
                        type="button"
                        className={`nav-btn ${pathname === item.path ? "active" : ""}`}
                        onClick={() => navigate(item.path)}
                        aria-label={item.label}
                        title={item.label}
                        aria-current={pathname === item.path ? "page" : undefined}
                      >
                        <Icon size={17} />
                        <span className="nav-label">{item.label}</span>
                      </button>
                    );
                  })}
                </div>
              ))}
            </nav>

            <div className="sidebar-footer">
              <div className="sidebar-meta">
                <div style={{ fontWeight: 600 }}>{user.full_name}</div>
                <div style={{ color: "var(--silver-sage)", marginBottom: 10 }}>
                  {user.role} {isGuest ? "• Isolated Session" : `• ${user.department}`}
                </div>
              </div>
              <button
                type="button"
                className="nav-btn"
                style={{ padding: "8px 10px", background: "var(--deep-slate)", color: "var(--cloud-white)", marginBottom: 6 }}
                onClick={() => navigate("/")}
                title="Public Homepage"
              >
                <ArrowLeft size={16} />
                <span className="nav-label">Public Homepage</span>
              </button>
              {isGuest && (
                <button
                  type="button"
                  className="nav-btn"
                  style={{ padding: "8px 10px", background: "var(--deep-slate)", color: "var(--seafoam)", marginBottom: 6 }}
                  onClick={handleResetGuestWorkspace}
                  title="Reset Guest Workspace"
                  aria-label="Reset Guest Workspace"
                >
                  <RotateCcw size={16} />
                  <span className="nav-label">Reset Guest Workspace</span>
                </button>
              )}
              <button
                type="button"
                className="nav-btn"
                style={{ padding: "8px 10px", background: "var(--deep-slate)", color: "var(--cloud-white)" }}
                onClick={handleLogout}
                title={isGuest ? "Exit Guest Session" : "Sign Out"}
              >
                <LogOut size={16} />
                <span className="nav-label">{isGuest ? "Exit Guest Session" : "Sign Out"}</span>
              </button>
            </div>
          </aside>

          <main className="main-area">
            <header className="topbar">
              <div>
                <nav className="breadcrumbs" aria-label="Breadcrumb">
                  <button type="button" className="crumb-link" onClick={() => navigate("/")}>Resolvanta</button>
                  <ChevronRight size={12} />
                  <span>{activeGroup}</span>
                  <ChevronRight size={12} />
                  <strong>{activeTitle}</strong>
                </nav>
                <h1>{activeTitle}</h1>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 10, position: "relative" }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "5px 10px", fontSize: "0.78rem" }}
                  onClick={toggleTheme}
                  aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
                  title={theme === "dark" ? "Light theme" : "Dark theme"}
                >
                  {theme === "dark" ? <Sun size={14} /> : <Moon size={14} />}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "5px 10px", fontSize: "0.78rem" }}
                  onClick={() => setShowSearch((v) => !v)}
                  title="Global Search (Ctrl+K)"
                >
                  <Search size={14} /> Search (Ctrl+K)
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "5px 10px", fontSize: "0.78rem" }}
                  onClick={() => setShowTour(true)}
                  title="Guided Product Tour"
                >
                  <Compass size={14} /> Tour
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "5px 10px", fontSize: "0.78rem", position: "relative" }}
                  onClick={() => setShowNotifs((v) => !v)}
                  aria-label="Notifications"
                >
                  <Bell size={14} />
                  {notifications.filter((n) => !n.is_read).length > 0 && (
                    <span className="badge badge-critical" style={{ marginLeft: 4, padding: "1px 5px", fontSize: "0.68rem" }}>
                      {notifications.filter((n) => !n.is_read).length}
                    </span>
                  )}
                </button>
                <button
                  type="button"
                  className="version-pill"
                  onClick={() => setShowWhatsNew(true)}
                  title="View What's New & Release Notes"
                >
                  {hasUnreadUpdate && <span className="update-dot" aria-label="New update available" />}
                  v{releasesData.currentVersion}
                </button>
                <span className="mono" style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                  {isGuest ? "guest-session" : user.email}
                </span>

                <FloatingResolveAi open={aiOpen} onToggle={setAiOpen} />
                {showNotifs && (
                  <div className="card" style={{ position: "absolute", top: "100%", right: 0, width: "min(320px, 100%)", zIndex: 50, padding: 12 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                      <strong style={{ fontSize: "0.86rem" }}>Notifications</strong>
                      <button type="button" className="btn btn-secondary" style={{ padding: "2px 8px", fontSize: "0.72rem" }} onClick={handleMarkAllRead}>
                        Mark all read
                      </button>
                    </div>
                    {notifications.length === 0 ? (
                      <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>No notifications yet.</div>
                    ) : (
                      <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 240, overflowY: "auto" }}>
                        {notifications.slice(0, 8).map((n) => (
                          <button
                            key={n.id}
                            type="button"
                            className="btn btn-secondary"
                            style={{ textAlign: "left", padding: "6px 8px", opacity: n.is_read ? 0.65 : 1 }}
                            onClick={() => {
                              setShowNotifs(false);
                              navigate(n.link_path || "/workspace");
                            }}
                          >
                            <div style={{ fontWeight: 600, fontSize: "0.78rem" }}>{n.title}</div>
                            <div style={{ fontSize: "0.74rem", color: "var(--text-secondary)" }}>{n.message}</div>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </header>

            {showSearch && (
              <div className="cmd-palette-backdrop" onClick={() => setShowSearch(false)} role="dialog" aria-modal="true" aria-label="Command palette">
                <div className="cmd-palette" onClick={(e) => e.stopPropagation()}>
                  <div style={{ display: "flex", gap: 8 }}>
                    <input
                      className="input"
                      autoFocus
                      placeholder="Type to search incidents, problems, assets, KB, or jump to a module..."
                      value={searchQuery}
                      onChange={(e) => handleGlobalSearch(e.target.value)}
                    />
                    <button type="button" className="btn btn-secondary" onClick={() => setShowSearch(false)}>Esc</button>
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 10, maxHeight: 260, overflowY: "auto" }}>
                    {searchQuery.trim().length < 2
                      ? allNavItems.map((item) => (
                          <button
                            key={`jump-${item.path}`}
                            type="button"
                            className="btn btn-secondary"
                            style={{ display: "flex", justifyContent: "space-between", textAlign: "left" }}
                            onClick={() => {
                              setShowSearch(false);
                              navigate(item.path);
                            }}
                          >
                            <span><strong>Jump to {item.label}</strong></span>
                            <span className="mono" style={{ fontSize: "0.74rem" }}>{item.group}</span>
                          </button>
                        ))
                      : searchResults.length === 0
                        ? <div style={{ fontSize: "0.82rem", color: "var(--text-muted)", padding: "6px 2px" }}>No matching records found.</div>
                        : searchResults.map((r, idx) => (
                            <button
                              key={`${r.type}-${r.id}-${idx}`}
                              type="button"
                              className="btn btn-secondary"
                              style={{ display: "flex", justifyContent: "space-between", textAlign: "left" }}
                              onClick={() => {
                                setShowSearch(false);
                                navigate(r.path);
                              }}
                            >
                              <span><strong>[{r.type}]</strong> {r.title}</span>
                              <span className="mono" style={{ fontSize: "0.74rem" }}>{r.subtitle}</span>
                            </button>
                          ))}
                  </div>
                </div>
              </div>
            )}

            {toastMsg && (
              <div className="toast-banner" role="status" aria-live="polite">
                {toastMsg}
              </div>
            )}

            {showTour && (
              <div className="card" style={{ margin: "12px 24px 0", border: "1px solid var(--accent)" }}>
                <div className="toolbar" style={{ marginBottom: 8 }}>
                  <strong>Guided Product Tour — Resolvanta IT Operations Platform</strong>
                  <button type="button" className="btn btn-secondary" onClick={() => setShowTour(false)}>Close</button>
                </div>
                <ol style={{ margin: 0, paddingLeft: 20, fontSize: "0.86rem", display: "flex", flexDirection: "column", gap: 4 }}>
                  <li><strong>Dashboard (/workspace):</strong> View open tickets, SLA warnings, recent checks, and AI status in one place.</li>
                  <li><strong>Diagnostics Center (/workspace/diagnostics):</strong> Run safe public website checks (DNS, HTTP, SSL/TLS) and read-only API tests.</li>
                  <li><strong>Service Ops (/workspace/ops):</strong> Track problems, changes, IT assets, service dependencies, and automation rules.</li>
                  <li><strong>Incidents &amp; Queues (/workspace/incidents):</strong> Manage 26 practice tickets across 6 technician queues, Service Requests, L1/L2 escalation, and War Room timelines.</li>
                  <li><strong>Analytics (/workspace/analytics):</strong> Check SLA compliance, resolution times, and export CSV reports safely.</li>
                </ol>
              </div>
            )}

            <div className="content">
              {isGuest && (
                <div className="alert-info" style={{ fontSize: "0.82rem", marginBottom: 16 }}>
                  <strong>Privacy-First Anonymous Workspace:</strong> No account, email, or password is required.
                  Your tickets and analytics are strictly isolated to your browser session and expire automatically.
                </div>
              )}
              {pathname === "/workspace" && (
                <DashboardPage onOpenIncidents={() => navigate("/workspace/incidents")} />
              )}
              {pathname === "/workspace/incidents" && <IncidentsPage user={user} />}
              {pathname === "/workspace/diagnostics" && (
                <DiagnosticsPage onOpenIncidents={() => navigate("/workspace/incidents")} />
              )}
              {pathname === "/workspace/ops" && <ServiceOpsPage />}
              {pathname === "/workspace/analytics" && <AnalyticsPage />}
              {pathname === "/workspace/admin" && !isGuest && user.role === "Administrator" && (
                <AdminPage />
              )}
            </div>
          </main>
        </div>
      );
    }
  } else {
    // Public Product Website Routes: /, /knowledge-base, /faq, /changelog, /about
    let publicInner = (
      <HomePage
        onLaunchWorkspace={handleLaunchWorkspace}
        onOpenAi={() => setAiOpen(true)}
      />
    );
    if (pathname === "/knowledge-base") {
      publicInner = (
        <div className="site-container" style={{ padding: "40px 24px" }}>
          <div style={{ marginBottom: 20 }}>
            <h1 style={{ fontSize: "1.85rem", color: "var(--cloud-white)", marginBottom: 6 }}>
              Knowledge Base
            </h1>
            <p style={{ color: "var(--silver-sage)", margin: 0 }}>
              Searchable technical support runbooks with Windows, Linux, and networking commands.
            </p>
          </div>
          <KnowledgeBasePage user={user || { role: "Employee" }} />
        </div>
      );
    } else if (pathname === "/faq") {
      publicInner = <FaqPage />;
    } else if (pathname === "/changelog") {
      publicInner = (
        <div className="site-container" style={{ padding: "40px 24px", maxWidth: 920 }}>
          <h1 style={{ fontSize: "1.85rem", color: "var(--cloud-white)", marginBottom: 16 }}>
            Product Updates &amp; Release Notes
          </h1>
          <ReleaseNotesPage />
        </div>
      );
    } else if (pathname === "/about") {
      publicInner = <AboutPage onLaunchWorkspace={handleLaunchWorkspace} />;
    }

    content = (
      <PublicLayout
        onLaunchWorkspace={handleLaunchWorkspace}
        hasUnreadUpdate={hasUnreadUpdate}
        onOpenWhatsNew={() => setShowWhatsNew(true)}
      >
        {publicInner}
      </PublicLayout>
    );
  }

  return (
    <>
      {content}
      {(!isWorkspaceRoute || !user) && <FloatingResolveAi open={aiOpen} onToggle={setAiOpen} />}
      {showWhatsNew && (
        <WhatsNewModal
          release={latestRelease}
          onDismiss={dismissWhatsNew}
          onExplore={exploreWhatsNew}
        />
      )}
    </>
  );
}
