"use client";
import React, { useEffect, useRef, useState } from "react";
import { ChevronDown, Menu, Moon, Sun, X } from "lucide-react";
import BrandLogo from "./BrandLogo";
import { useTheme } from "./ThemeProvider";
import releasesData from "../data/releases.json";
import { navigate } from "../router";

export default function PublicLayout({
  children,
  onLaunchWorkspace,
  hasUnreadUpdate,
  onOpenWhatsNew,
}) {
  const [openMenu, setOpenMenu] = useState(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const { theme, toggleTheme } = useTheme();
  const navRef = useRef(null);

  useEffect(() => {
    function onDocClick(e) {
      if (navRef.current && !navRef.current.contains(e.target)) {
        setOpenMenu(null);
      }
    }
    function onKeyDown(e) {
      if (e.key === "Escape") {
        setOpenMenu(null);
        setMobileOpen(false);
      }
    }
    document.addEventListener("mousedown", onDocClick);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  function go(path) {
    setOpenMenu(null);
    setMobileOpen(false);
    navigate(path);
  }

  return (
    <div className="site-shell">
      <header className="site-nav" ref={navRef}>
        <div className="site-nav-inner">
          <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
            <button
              type="button"
              onClick={() => go("/")}
              style={{ background: "none", border: "none", padding: 0, cursor: "pointer" }}
              aria-label="Resolvanta Home"
            >
              <BrandLogo variant="wordmark" />
            </button>

            <nav className="site-nav-links" aria-label="Main navigation">
              <div className="nav-dropdown-wrap">
                <button
                  type="button"
                  className="site-nav-link"
                  aria-expanded={openMenu === "product"}
                  onClick={() => setOpenMenu(openMenu === "product" ? null : "product")}
                >
                  Product <ChevronDown size={14} />
                </button>
                {openMenu === "product" && (
                  <div className="dropdown-panel">
                    <button type="button" className="dropdown-item" onClick={() => { setOpenMenu(null); onLaunchWorkspace("/workspace/incidents"); }}>
                      <strong>Incident Management</strong>
                      <span className="dropdown-item-desc">Full ITIL lifecycle from Open to Closed</span>
                    </button>
                    <button type="button" className="dropdown-item" onClick={() => { setOpenMenu(null); onLaunchWorkspace("/workspace/diagnostics"); }}>
                      <strong>Diagnostics Center</strong>
                      <span className="dropdown-item-desc">Check public website DNS, HTTP, SSL/TLS &amp; APIs</span>
                    </button>
                    <button type="button" className="dropdown-item" onClick={() => { setOpenMenu(null); onLaunchWorkspace("/workspace/ops"); }}>
                      <strong>Service Ops</strong>
                      <span className="dropdown-item-desc">Problems, Changes, Assets &amp; Runbooks</span>
                    </button>
                    <button type="button" className="dropdown-item" onClick={() => { setOpenMenu(null); onLaunchWorkspace("/workspace/analytics"); }}>
                      <strong>Service Analytics</strong>
                      <span className="dropdown-item-desc">Live metrics &amp; sanitised CSV export</span>
                    </button>
                    <button type="button" className="dropdown-item" onClick={() => { setOpenMenu(null); onLaunchWorkspace("/workspace"); }}>
                      <strong>Guest Workspace</strong>
                      <span className="dropdown-item-desc">Isolated session — no account required</span>
                    </button>
                  </div>
                )}
              </div>

              <div className="nav-dropdown-wrap">
                <button
                  type="button"
                  className="site-nav-link"
                  aria-expanded={openMenu === "resources"}
                  onClick={() => setOpenMenu(openMenu === "resources" ? null : "resources")}
                >
                  Resources <ChevronDown size={14} />
                </button>
                {openMenu === "resources" && (
                  <div className="dropdown-panel">
                    <button type="button" className="dropdown-item" onClick={() => go("/knowledge-base")}>
                      <strong>Knowledge Base</strong>
                      <span className="dropdown-item-desc">Windows, Linux &amp; networking runbooks</span>
                    </button>
                    <button type="button" className="dropdown-item" onClick={() => go("/faq")}>
                      <strong>FAQ</strong>
                      <span className="dropdown-item-desc">Common questions &amp; security model</span>
                    </button>
                    <button type="button" className="dropdown-item" onClick={() => go("/about")}>
                      <strong>About Resolvanta</strong>
                      <span className="dropdown-item-desc">Architecture, stack &amp; design principles</span>
                    </button>
                  </div>
                )}
              </div>

              <button type="button" className="site-nav-link" onClick={() => go("/changelog")}>
                {hasUnreadUpdate && <span className="update-dot" aria-label="New release available" />}
                What&apos;s New
              </button>
            </nav>
          </div>

          <div className="site-nav-actions">
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: "6px 9px", display: "inline-flex", alignItems: "center" }}
              onClick={toggleTheme}
              aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
              title={theme === "dark" ? "Light theme" : "Dark theme"}
            >
              {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
            </button>
            <button
              type="button"
              className="btn-lime"
              style={{ padding: "7px 15px", fontSize: "0.85rem" }}
              onClick={() => onLaunchWorkspace("/workspace")}
            >
              Launch Workspace
            </button>
          </div>

          <button
            type="button"
            className="mobile-menu-btn"
            aria-label={mobileOpen ? "Close menu" : "Open menu"}
            onClick={() => setMobileOpen((v) => !v)}
          >
            {mobileOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>

        {mobileOpen && (
          <div className="mobile-drawer">
            <button type="button" className="site-nav-link" onClick={() => { setMobileOpen(false); onLaunchWorkspace("/workspace/incidents"); }}>
              Incident Management
            </button>
            <button type="button" className="site-nav-link" onClick={() => { setMobileOpen(false); onLaunchWorkspace("/workspace/diagnostics"); }}>
              Live Diagnostics
            </button>
            <button type="button" className="site-nav-link" onClick={() => { setMobileOpen(false); onLaunchWorkspace("/workspace/analytics"); }}>
              Service Analytics
            </button>
            <button type="button" className="site-nav-link" onClick={() => go("/knowledge-base")}>
              Knowledge Base
            </button>
            <button type="button" className="site-nav-link" onClick={() => go("/faq")}>
              FAQ
            </button>
            <button type="button" className="site-nav-link" onClick={() => go("/changelog")}>
              What&apos;s New (v{releasesData.currentVersion})
            </button>
            <button type="button" className="site-nav-link" onClick={() => go("/about")}>
              About
            </button>
            <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={toggleTheme}
                aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
              >
                {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
              </button>
              <button type="button" className="btn-lime" style={{ flex: 1 }} onClick={() => { setMobileOpen(false); onLaunchWorkspace("/workspace"); }}>
                Launch Workspace
              </button>
            </div>
          </div>
        )}
      </header>

      <main style={{ flex: 1 }}>{children}</main>

      <footer className="site-footer">
        <div className="footer-grid">
          <div>
            <BrandLogo variant="full" dark />
            <p style={{ color: "var(--silver-sage)", fontSize: "0.86rem", marginTop: 12, maxWidth: 300 }}>
              A simple, secure IT Service Desk, Live Diagnostics, and Service Analytics platform
              for day-to-day support work.
            </p>
          </div>
          <div>
            <div className="footer-heading">Product</div>
            <button type="button" className="footer-link" onClick={() => onLaunchWorkspace("/workspace")}>Guest Workspace</button>
            <button type="button" className="footer-link" onClick={() => onLaunchWorkspace("/workspace/incidents")}>Incident Management</button>
            <button type="button" className="footer-link" onClick={() => onLaunchWorkspace("/workspace/diagnostics")}>Live Diagnostics</button>
            <button type="button" className="footer-link" onClick={() => onLaunchWorkspace("/workspace/analytics")}>Service Analytics</button>
          </div>
          <div>
            <div className="footer-heading">Resources</div>
            <button type="button" className="footer-link" onClick={() => go("/knowledge-base")}>Knowledge Base</button>
            <button type="button" className="footer-link" onClick={() => go("/faq")}>FAQ</button>
            <button type="button" className="footer-link" onClick={() => go("/changelog")}>What&apos;s New</button>
            <button type="button" className="footer-link" onClick={() => go("/about")}>About Resolvanta</button>
          </div>
          <div>
            <div className="footer-heading">Trust &amp; Legal</div>
            <button type="button" className="footer-link" onClick={() => go("/about#privacy")}>Privacy</button>
            <button type="button" className="footer-link" onClick={() => go("/about#terms")}>Terms</button>
            <button type="button" className="footer-link" onClick={() => go("/about#security")}>Security</button>
            <button type="button" className="footer-link" onClick={onOpenWhatsNew}>What&apos;s New</button>
          </div>
        </div>

        <div className="footer-bottom">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span className="mono" style={{ color: "var(--seafoam)" }}>● ISOLATED GUEST WORKSPACE</span>
            <span>|</span>
            <button
              type="button"
              className="footer-link mono"
              style={{ marginBottom: 0 }}
              onClick={() => go("/changelog")}
            >
              v{releasesData.currentVersion}
            </button>
          </div>
          <div>&copy; 2026 Harshith &bull; MIT License</div>
        </div>
      </footer>
    </div>
  );
}
