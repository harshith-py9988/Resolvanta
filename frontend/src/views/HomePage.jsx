"use client";
import React, { useState } from "react";
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  Bot,
  CheckCircle2,
  ChevronDown,
  ShieldCheck,
  Terminal,
  Ticket,
} from "lucide-react";
import releasesData from "../data/releases.json";
import { navigate } from "../router";

const FAQ_PREVIEW = [
  {
    q: "Do I need an account to test Resolvanta?",
    a: "No. Clicking Launch Workspace passes a quick Cloudflare Turnstile verification check and creates an isolated anonymous guest session—no sign-up or personal data required.",
  },
  {
    q: "Do diagnostic checks run commands on my computer?",
    a: "No. Resolvanta only runs safe, read-only web checks (DNS, HTTP, and TLS) on public websites from an isolated server worker. It never runs commands on your device.",
  },
  {
    q: "How does Resolve AI handle privacy and external AI providers?",
    a: "Resolve AI supports Local KB (offline), OpenRouter free-tier, and Google Gemini free-tier models. Greetings stay local, technical prompts are sanitized, and any provider error falls back cleanly to Local KB.",
  },
  {
    q: "How are Live Diagnostics secured across public websites?",
    a: "Tier 0 runs read-only GET/HEAD checks on validated public sites in an isolated worker (10s timeout, 1 MB cap, no cookies/JS) while blocking private/internal IPs and unsafe redirects. Advanced API and browser checks require verified domain ownership.",
  },
];

export default function HomePage({ onLaunchWorkspace, onOpenAi }) {
  const [previewTab, setPreviewTab] = useState("incident");
  const [openFaq, setOpenFaq] = useState(0);
  const latest = releasesData.releases[0];

  return (
    <div>
      {/* 1. HERO SECTION */}
      <section className="hero-section">
        <div className="hero-grid">
          <div>
            <div className="hero-badge">
              <span>●</span> v{releasesData.currentVersion} • No account required
            </div>
            <h1 className="hero-title">From incident to resolution.</h1>
            <p className="hero-sub">
              A modern IT Help Desk for technician queues, service requests, live diagnostics, AI triage,
              and SLA analytics. Practise with 26 realistic tickets, run safe public website DNS/HTTP/TLS
              checks, and export clean CSV reports in a private guest workspace.
            </p>
            <div className="hero-ctas">
              <button
                type="button"
                className="btn-lime"
                onClick={() => onLaunchWorkspace("/workspace")}
              >
                Launch Workspace <ArrowRight size={16} />
              </button>
              <a href="#product-preview" className="btn-outline-dark">
                Explore Product
              </a>
            </div>
          </div>

          <div className="hero-pillars">
            <div className="pillar-row">
              <Ticket size={20} color="#C9F5AD" style={{ flexShrink: 0, marginTop: 2 }} />
              <div>
                <strong style={{ color: "var(--cloud-white)" }}>Help Desk Queues &amp; Lifecycle</strong>
                <div style={{ fontSize: "0.86rem", color: "var(--silver-sage)" }}>
                  Technician queues, Service Requests, L1/L2 escalation, and <span className="mono">Open → Closed</span> SLA tracking.
                </div>
              </div>
            </div>
            <div className="pillar-row">
              <Terminal size={20} color="#7ADCC4" style={{ flexShrink: 0, marginTop: 2 }} />
              <div>
                <strong style={{ color: "var(--cloud-white)" }}>Public Website Diagnostics</strong>
                <div style={{ fontSize: "0.86rem", color: "var(--silver-sage)" }}>
                  Read-only DNS, HTTP, TLS certificate, and redirect checks for public websites.
                </div>
              </div>
            </div>
            <div className="pillar-row">
              <BarChart3 size={20} color="#C9F5AD" style={{ flexShrink: 0, marginTop: 2 }} />
              <div>
                <strong style={{ color: "var(--cloud-white)" }}>SQL Analytics &amp; CSV Export</strong>
                <div style={{ fontSize: "0.86rem", color: "var(--silver-sage)" }}>
                  Resolution rate, SLA compliance, and formula-sanitized CSV exports for Excel &amp; Power BI.
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 2. INTERACTIVE PRODUCT PREVIEW */}
      <section id="product-preview" className="preview-band">
        <div className="site-container" style={{ marginBottom: 22 }}>
          <h2 style={{ fontSize: "1.65rem", color: "var(--cloud-white)", marginBottom: 6 }}>
            Built for real-world service desk investigations
          </h2>
          <p style={{ color: "var(--silver-sage)", margin: 0 }}>
            Preview how incident triage, simulated diagnostics, and Resolve AI work together.
          </p>
        </div>

        <div className="preview-window">
          <div className="preview-tabs" role="tablist" aria-label="Product preview tabs">
            <button
              type="button"
              role="tab"
              aria-selected={previewTab === "incident"}
              className={`preview-tab ${previewTab === "incident" ? "active" : ""}`}
              onClick={() => setPreviewTab("incident")}
            >
              1. Incident Investigation
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={previewTab === "terminal"}
              className={`preview-tab ${previewTab === "terminal" ? "active" : ""}`}
              onClick={() => setPreviewTab("terminal")}
            >
              2. Simulated Terminal
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={previewTab === "ai"}
              className={`preview-tab ${previewTab === "ai" ? "active" : ""}`}
              onClick={() => setPreviewTab("ai")}
            >
              3. Resolve AI Assistance
            </button>
          </div>

          <div className="preview-body">
            {previewTab === "incident" && (
              <>
                <div>
                  <div className="mono" style={{ fontSize: "0.78rem", color: "var(--seafoam)" }}>
                    INC-2026-0001 • HIGH PRIORITY • IN PROGRESS
                  </div>
                  <h3 style={{ fontSize: "1.25rem", color: "var(--cloud-white)", margin: "8px 0 10px" }}>
                    Unable to access websites despite being connected to Wi-Fi
                  </h3>
                  <p style={{ color: "var(--silver-sage)", fontSize: "0.92rem" }}>
                    Track every step from initial symptom report to verified root cause and SLA-compliant closure.
                  </p>
                  <button
                    type="button"
                    className="btn-lime"
                    style={{ marginTop: 10 }}
                    onClick={() => onLaunchWorkspace("/workspace/incidents")}
                  >
                    Try in Guest Workspace
                  </button>
                </div>
                <div className="terminal-box">
                  {`Status:       In Progress\nCategory:     Network Connectivity / DNS\nSLA Target:   8 hours\nRoot Cause:   Stale static DNS server 10.99.99.50 unreachable\nResolution:   Switched Wi-Fi DNS to automatic DHCP + ipconfig /flushdns\nVerification: nslookup example.com returns valid A record`}
                </div>
              </>
            )}

            {previewTab === "terminal" && (
              <>
                <div>
                  <div className="mono" style={{ fontSize: "0.78rem", color: "var(--soft-lime)" }}>
                    SAFE PUBLIC WEBSITE CHECKS
                  </div>
                  <h3 style={{ fontSize: "1.25rem", color: "var(--cloud-white)", margin: "8px 0 10px" }}>
                    Check website DNS, SSL/TLS, and HTTP status safely
                  </h3>
                  <p style={{ color: "var(--silver-sage)", fontSize: "0.92rem" }}>
                    Inspect public domain DNS records, SSL/TLS certificate expiry, redirect chains, and
                    response speed from an isolated server worker.
                  </p>
                  <button
                    type="button"
                    className="btn-lime"
                    style={{ marginTop: 10 }}
                    onClick={() => onLaunchWorkspace("/workspace/diagnostics")}
                  >
                    Open Live Diagnostics
                  </button>
                </div>
                <div className="terminal-box">
                  {`$ dns_lookup example.com\nResolved: 93.184.216.34 (port 443)\n\n$ http_probe https://example.com\nHTTP 200 Healthy | 42ms | 0 redirects\n\n$ tls_inspect example.com\nTLSv1.3 Valid | Expires in 180 day(s)`}
                </div>
              </>
            )}

            {previewTab === "ai" && (
              <>
                <div>
                  <div className="mono" style={{ fontSize: "0.78rem", color: "var(--seafoam)" }}>
                    LOCAL KB FALLBACK ACTIVE
                  </div>
                  <h3 style={{ fontSize: "1.25rem", color: "var(--cloud-white)", margin: "8px 0 10px" }}>
                    Context-aware troubleshooting guidance
                  </h3>
                  <p style={{ color: "var(--silver-sage)", fontSize: "0.92rem" }}>
                    Resolve AI answers support questions using the Knowledge Base first, with optional
                    OpenRouter and Gemini free-tier models when enabled.
                  </p>
                  <button type="button" className="btn-lime" style={{ marginTop: 10 }} onClick={onOpenAi}>
                    Open Resolve AI Chat
                  </button>
                </div>
                <div className="terminal-box">
                  {`[Mode: local_kb_fallback]\nRecommended Knowledge Base Guidance:\n- Resolving DNS Failures When Connected to Wi-Fi\n  1. Run ipconfig /all to inspect assigned DNS server.\n  2. Ping 8.8.8.8 to isolate Layer 3 vs DNS.\n  3. Switch DNS to DHCP and run ipconfig /flushdns.`}
                </div>
              </>
            )}
          </div>
        </div>
      </section>

      {/* 3. CORE MODULES GRID */}
      <section className="band-section">
        <div className="site-container">
          <h2 style={{ fontSize: "1.7rem", color: "var(--cloud-white)", marginBottom: 8 }}>
            Everything needed for end-to-end IT support
          </h2>
          <p style={{ color: "var(--silver-sage)", marginBottom: 28 }}>
            Six integrated modules backed by a MySQL-compatible database and strict security controls.
          </p>

          <div className="band-grid">
            <div className="dark-card">
              <Ticket size={22} color="#C9F5AD" style={{ marginBottom: 10 }} />
              <h3>Incident Management</h3>
              <p>Create tickets, assign engineers, log troubleshooting notes, document root causes, and reopen resolved issues.</p>
            </div>
            <div className="dark-card">
              <Terminal size={22} color="#7ADCC4" style={{ marginBottom: 10 }} />
              <h3>Live Website Diagnostics</h3>
              <p>Check DNS records, HTTP status, SSL/TLS certificates, and redirects safely without risking internal networks.</p>
            </div>
            <div className="dark-card">
              <Bot size={22} color="#C9F5AD" style={{ marginBottom: 10 }} />
              <h3>AI-Powered Support</h3>
              <p>Floating Resolve AI assistant with Local KB fallback and configurable OpenRouter/Gemini provider architecture.</p>
            </div>
            <div className="dark-card">
              <BookOpen size={22} color="#7ADCC4" style={{ marginBottom: 10 }} />
              <h3>Knowledge Base</h3>
              <p>Searchable runbooks with Windows, Linux, and networking diagnostic commands and verification steps.</p>
            </div>
            <div className="dark-card">
              <BarChart3 size={22} color="#C9F5AD" style={{ marginBottom: 10 }} />
              <h3>Service Analytics</h3>
              <p>Live SQL-calculated resolution rate, average resolution time, SLA compliance, and Excel/Power BI CSV export.</p>
            </div>
            <div className="dark-card">
              <ShieldCheck size={22} color="#7ADCC4" style={{ marginBottom: 10 }} />
              <h3>Isolated Guest Workspace</h3>
              <p>Test the full incident workflow immediately with HttpOnly session isolation, CSRF tokens, and zero admin exposure.</p>
            </div>
          </div>
        </div>
      </section>

      {/* 4. PRODUCT UPDATES (WHAT'S NEW) */}
      <section className="band-section">
        <div className="site-container">
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-end", gap: 16, marginBottom: 22 }}>
            <div>
              <div className="mono" style={{ fontSize: "0.78rem", color: "var(--soft-lime)" }}>
                RECENTLY SHIPPED • v{latest.version} ({latest.date})
              </div>
              <h2 style={{ fontSize: "1.65rem", color: "var(--cloud-white)", margin: "6px 0 0" }}>
                {latest.title}
              </h2>
            </div>
            <button type="button" className="btn-outline-dark" onClick={() => navigate("/changelog")}>
              View Full Changelog <ArrowRight size={15} />
            </button>
          </div>

          <div className="band-grid">
            <div className="dark-card">
              <h3 style={{ color: "var(--soft-lime)" }}>New Features</h3>
              <ul style={{ margin: 0, paddingLeft: 18, color: "var(--silver-sage)", fontSize: "0.88rem" }}>
                {latest.new_features.map((f, i) => <li key={i} style={{ marginBottom: 6 }}>{f}</li>)}
              </ul>
            </div>
            <div className="dark-card">
              <h3 style={{ color: "var(--seafoam)" }}>Security Updates</h3>
              <ul style={{ margin: 0, paddingLeft: 18, color: "var(--silver-sage)", fontSize: "0.88rem" }}>
                {latest.security_updates.map((s, i) => <li key={i} style={{ marginBottom: 6 }}>{s}</li>)}
              </ul>
            </div>
          </div>
        </div>
      </section>

      {/* 5. FAQ PREVIEW & CLOSING CTA */}
      <section className="band-section" style={{ borderBottom: "none" }}>
        <div className="site-container" style={{ maxWidth: 860 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 18 }}>
            <h2 style={{ fontSize: "1.6rem", color: "var(--cloud-white)", margin: 0 }}>
              Frequently Asked Questions
            </h2>
            <button type="button" className="footer-link" onClick={() => navigate("/faq")}>
              All FAQs →
            </button>
          </div>

          <div>
            {FAQ_PREVIEW.map((item, idx) => (
              <div key={idx} className="faq-item">
                <button
                  type="button"
                  className="faq-trigger"
                  aria-expanded={openFaq === idx}
                  onClick={() => setOpenFaq(openFaq === idx ? -1 : idx)}
                >
                  <span>{item.q}</span>
                  <ChevronDown
                    size={18}
                    style={{
                      transform: openFaq === idx ? "rotate(180deg)" : "none",
                      transition: "transform 0.15s ease",
                    }}
                  />
                </button>
                {openFaq === idx && <div className="faq-answer">{item.a}</div>}
              </div>
            ))}
          </div>

          <div className="dark-card" style={{ marginTop: 44, textAlign: "center", padding: 32 }}>
            <CheckCircle2 size={28} color="#C9F5AD" style={{ marginBottom: 10 }} />
            <h2 style={{ fontSize: "1.6rem", color: "var(--cloud-white)", marginBottom: 10 }}>
              Ready to investigate your first incident?
            </h2>
            <p style={{ color: "var(--silver-sage)", marginBottom: 20 }}>
              Launch the isolated Guest Workspace in one click — no registration or password required.
            </p>
            <button
              type="button"
              className="btn-lime"
              onClick={() => onLaunchWorkspace("/workspace")}
            >
              Launch Workspace <ArrowRight size={16} />
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
