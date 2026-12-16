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
  Sparkles,
  Terminal,
  Ticket,
} from "lucide-react";
import releasesData from "../data/releases.json";
import { navigate } from "../router";

const FAQ_PREVIEW = [
  {
    q: "Do I need an account to test Resolvanta?",
    a: "When you click Launch Workspace, a quick Cloudflare check runs. It creates an isolated anonymous guest session with no sign-up or personal data required.",
  },
  {
    q: "How are website checks protected?",
    a: "SSRF (Server-Side Request Forgery) protection blocks public website checks from reaching private or internal IPs. Checks run read-only GET/HEAD requests in an isolated worker with a 10-second timeout and 1 MB limit, and never run commands on your computer.",
  },
  {
    q: "How does Resolve AI handle privacy and external AI providers?",
    a: "Resolve AI uses the built-in Knowledge Base by default, with optional OpenRouter and Google Gemini free-tier models after workspace verification. Technical prompts are sanitised and any provider error falls back to the built-in Knowledge Base.",
  },
  {
    q: "What do SLA and CSRF mean in Resolvanta?",
    a: "SLA (Service Level Agreement) sets target resolution times by ticket priority. CSRF (Cross-Site Request Forgery) protection checks session-bound tokens and request origins so only your active session can update records.",
  },
];

const SHOWCASE_TABS = [
  {
    id: "incident",
    step: "01",
    label: "Incident Triage & Queues",
    summary: "Route tickets across 6 L1/L2 queues with SLA pause/breach tracking.",
    tag: "SAMPLE TICKET • INC-2026-0001 • HIGH PRIORITY • RESOLVED",
    title: "Unable to access websites despite being connected to Wi-Fi",
    desc: "Track every step from initial symptom report to verified root cause and SLA tracking.",
    ctaLabel: "Launch Workspace",
    ctaAction: (onLaunch) => onLaunch("/workspace/incidents"),
    terminal: `Sample ticket: INC-2026-0001\nQueue:         VPN & Network\nStatus:        Resolved (1h 40m — within 8h SLA)\nTimeline:      Opened 09:00 → Diagnosed 09:35 → Resolved 10:40\nRoot Cause:    Stale static DNS server 10.99.99.50 unreachable\nResolution:    Switched Wi-Fi DNS to DHCP + ipconfig /flushdns\nVerification:  nslookup example.com returns valid A record; user confirmed websites open`,
  },
  {
    id: "terminal",
    step: "02",
    label: "Live Website Diagnostics",
    summary: "Inspect DNS, TLS certificates, headers, and redirects in an isolated worker.",
    tag: "READ-ONLY PUBLIC DIAGNOSTICS • TIER 0",
    title: "Check website DNS, SSL/TLS, and HTTP status safely",
    desc: "Inspect public domain DNS records, SSL/TLS certificate expiry, redirect chains, and response speed from an isolated server worker.",
    ctaLabel: "Open Live Diagnostics",
    ctaAction: (onLaunch) => onLaunch("/workspace/diagnostics"),
    terminal: `$ dns_lookup example.com\nResolved: 93.184.216.34 (port 443)\n\n$ http_probe https://example.com\nHTTP 200 Healthy | 42ms | 0 redirects\n\n$ tls_inspect example.com\nTLSv1.3 Valid | Expires in 180 day(s)`,
  },
  {
    id: "ai",
    step: "03",
    label: "Resolve AI Guidance",
    summary: "Built-in Knowledge Base fallback paired with optional OpenRouter and Gemini free-tier models.",
    tag: "BUILT-IN KNOWLEDGE BASE READY",
    title: "Context-aware troubleshooting guidance",
    desc: "Resolve AI answers support questions using the built-in Knowledge Base first, with optional OpenRouter and Gemini free-tier models when enabled.",
    ctaLabel: "Open Resolve AI Chat",
    ctaAction: (_onLaunch, onOpenAi) => onOpenAi(),
    terminal: `[Built-in Knowledge Base]\nRecommended Guidance:\n- Resolving DNS Failures When Connected to Wi-Fi\n  1. Run ipconfig /all to inspect assigned DNS server.\n  2. Ping 8.8.8.8 to isolate Layer 3 vs DNS.\n  3. Switch DNS to DHCP and run ipconfig /flushdns.`,
  },
];

export default function HomePage({ onLaunchWorkspace, onOpenAi }) {
  const [previewTab, setPreviewTab] = useState("incident");
  const [openFaq, setOpenFaq] = useState(0);
  const latest = releasesData.releases[0];
  const activeTab = SHOWCASE_TABS.find((t) => t.id === previewTab) || SHOWCASE_TABS[0];

  return (
    <div>
      {/* 1. CENTERED EDITORIAL HERO + METRIC STRIP */}
      <section className="hero-section">
        <div className="hero-centered">
          <div className="hero-badge">
            <Sparkles size={13} />
            <span>v{releasesData.currentVersion} • Login-Free Guest Workspace</span>
          </div>
          <h1 className="hero-title">Resolve incidents with live evidence.</h1>
          <p className="hero-sub">
            An IT Service Desk for technician queues, service requests, safe public website
            diagnostics, AI-assisted triage, and SQL-backed SLA analytics.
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
              Explore Platform
            </a>
            <button type="button" className="btn-outline-dark" onClick={onOpenAi}>
              <Bot size={16} /> Ask Resolve AI
            </button>
          </div>

          <div className="hero-stat-strip">
            <div className="hero-stat-item">
              <div className="hero-stat-num">26</div>
              <div className="hero-stat-label">Practice Tickets per Guest</div>
            </div>
            <div className="hero-stat-item">
              <div className="hero-stat-num">6 Queues</div>
              <div className="hero-stat-label">L1/L2 Escalation Routing</div>
            </div>
            <div className="hero-stat-item">
              <div className="hero-stat-num">Isolated guest sessions</div>
              <div className="hero-stat-label">Turnstile + CSRF + SSRF protection</div>
            </div>
          </div>
        </div>
      </section>

      {/* 2. VERTICAL-RAIL INTERACTIVE SHOWCASE */}
      <section id="product-preview" className="preview-band">
        <div className="site-container">
          <div className="section-head">
            <span className="section-eyebrow">WORKFLOW SPOTLIGHT</span>
            <h2>Practise service desk investigations</h2>
            <p>See how ticket triage, public website checks, and Resolve AI work together.</p>
          </div>

          <div className="showcase-split">
            <div className="showcase-rail" role="tablist" aria-label="Product preview tabs">
              {SHOWCASE_TABS.map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={previewTab === tab.id}
                  className={`showcase-tab-card ${previewTab === tab.id ? "active" : ""}`}
                  onClick={() => setPreviewTab(tab.id)}
                >
                  <span className="showcase-step mono">{tab.step}</span>
                  <div>
                    <div className="showcase-tab-title">{tab.label}</div>
                    <div className="showcase-tab-desc">{tab.summary}</div>
                  </div>
                </button>
              ))}
            </div>

            <div className="showcase-stage">
              <div className="mono showcase-tag">{activeTab.tag}</div>
              <h3>{activeTab.title}</h3>
              <p>{activeTab.desc}</p>
              <div className="terminal-box">{activeTab.terminal}</div>
              <div style={{ marginTop: 16 }}>
                <button
                  type="button"
                  className="btn-lime"
                  onClick={() => activeTab.ctaAction(onLaunchWorkspace, onOpenAi)}
                >
                  {activeTab.ctaLabel} <ArrowRight size={15} />
                </button>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 3. ASYMMETRIC BENTO CAPABILITIES GRID */}
      <section className="band-section">
        <div className="site-container">
          <div className="section-head">
            <span className="section-eyebrow">CORE MODULES</span>
            <h2>Core tools for daily IT support</h2>
            <p>Six integrated modules backed by a relational database and strict security controls.</p>
          </div>

          <div className="bento-grid">
            <div className="dark-card bento-wide">
              <div className="card-icon-badge indigo">
                <Ticket size={20} />
              </div>
              <h3>Incident &amp; Request Management</h3>
              <p>
                Route incidents and service requests across 6 technician queues, calculate Impact × Urgency
                SLA targets, log troubleshooting notes, escalate L1/L2, and document verified root causes.
              </p>
            </div>
            <div className="dark-card">
              <div className="card-icon-badge emerald">
                <ShieldCheck size={20} />
              </div>
              <h3>Isolated Guest Workspace</h3>
              <p>
                Verify via Cloudflare Turnstile and test the full workflow immediately with HttpOnly cookies,
                CSRF protection, and no admin access for guests.
              </p>
            </div>
            <div className="dark-card">
              <div className="card-icon-badge indigo">
                <Terminal size={20} />
              </div>
              <h3>Live Website Diagnostics</h3>
              <p>
                Run read-only DNS, HTTP, TLS certificate, and redirect checks from an isolated worker with
                SSRF and private-IP blocking.
              </p>
            </div>
            <div className="dark-card">
              <div className="card-icon-badge emerald">
                <Bot size={20} />
              </div>
              <h3>Resolve AI Assistant</h3>
              <p>
                Full-screen mobile chat and expandable desktop panel with built-in Knowledge Base fallback
                plus optional OpenRouter and Gemini free-tier models.
              </p>
            </div>
            <div className="dark-card">
              <div className="card-icon-badge indigo">
                <BookOpen size={20} />
              </div>
              <h3>Knowledge Base</h3>
              <p>
                Searchable Windows, Linux, and networking runbooks with safe diagnostic commands and
                verification checklists.
              </p>
            </div>
            <div className="dark-card bento-full">
              <div className="card-icon-badge emerald">
                <BarChart3 size={20} />
              </div>
              <div>
                <h3>SQL Analytics &amp; CSV Exports</h3>
                <p>
                  Track live SLA compliance, resolution rate, queue distribution, and average resolution time,
                  and export formula-sanitised CSV reports ready for Excel and Power BI.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 4. WHAT'S NEW & FAQ SIDE-BY-SIDE SPLIT */}
      <section className="band-section" style={{ borderBottom: "none" }}>
        <div className="site-container">
          <div className="split-release-faq">
            <div className="dark-card release-highlight">
              <div className="mono" style={{ fontSize: "0.76rem", color: "var(--indigo)", fontWeight: 600 }}>
                WHAT&apos;S NEW • v{latest.version} ({latest.date})
              </div>
              <h2 style={{ fontSize: "1.45rem", margin: "8px 0 14px" }}>{latest.title}</h2>
              <div style={{ marginBottom: 14 }}>
                <strong style={{ fontSize: "0.85rem", color: "var(--emerald)" }}>Summary</strong>
                <ul className="release-list">
                  <li>Faster guest workspace startup and dashboard loading.</li>
                  <li>Updated sample ticket timeline, footer trust links, and Resolve AI fallback messages.</li>
                </ul>
              </div>
              <div style={{ marginBottom: 18 }}>
                <strong style={{ fontSize: "0.85rem", color: "var(--indigo)" }}>Security</strong>
                <ul className="release-list">
                  {latest.security_updates.map((s, i) => <li key={i}>{s}</li>)}
                </ul>
              </div>
              <button type="button" className="btn-outline-dark" onClick={() => navigate("/changelog")}>
                What&apos;s New <ArrowRight size={15} />
              </button>
            </div>

            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
                <h2 style={{ fontSize: "1.45rem", margin: 0 }}>Frequently Asked Questions</h2>
                <button type="button" className="footer-link" style={{ margin: 0 }} onClick={() => navigate("/faq")}>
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
                          flexShrink: 0,
                          transform: openFaq === idx ? "rotate(180deg)" : "none",
                          transition: "transform 0.15s ease",
                        }}
                      />
                    </button>
                    {openFaq === idx && <div className="faq-answer">{item.a}</div>}
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* 5. CLOSING INK & INDIGO CTA BANNER */}
          <div className="closing-cta-banner">
            <CheckCircle2 size={28} color="#B9B2F5" style={{ marginBottom: 10 }} />
            <h2>Ready to investigate your first incident?</h2>
            <p>
              Launch the isolated Guest Workspace — 26 practice tickets, live diagnostics,
              and Resolve AI with no sign-up required.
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
