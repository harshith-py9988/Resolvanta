"use client";
import React from "react";

export default function AboutPage({ onLaunchWorkspace }) {
  return (
    <div className="site-container" style={{ padding: "56px 24px", maxWidth: 920 }}>
      <h1 style={{ fontSize: "2rem", color: "var(--cloud-white)", marginBottom: 10 }}>
        About Resolvanta
      </h1>
      <p style={{ color: "var(--silver-sage)", fontSize: "1.02rem", marginBottom: 28 }}>
        Resolvanta is a clean, easy-to-use IT Service Desk &amp; Incident Management platform built
        for handling support tickets, checking public websites, and tracking SLA performance.
      </p>

      <div className="band-grid" style={{ marginBottom: 28 }}>
        <div className="dark-card">
          <h3>Frontend Architecture</h3>
          <p>
            Built with Next.js App Router, React, TypeScript, Tailwind CSS, Radix UI, TanStack Table,
            and Recharts with Light and Dark theme support.
          </p>
        </div>
        <div className="dark-card">
          <h3>Backend &amp; Database</h3>
          <p>
            Powered by Python FastAPI, Pydantic, SQLAlchemy, Alembic migrations, and TiDB/MariaDB
            for reliable tickets, technician queues, and SLA storage.
          </p>
        </div>
        <div className="dark-card">
          <h3>Live Diagnostics &amp; Resolve AI</h3>
          <p>
            Safe public website checks (DNS, HTTP, SSL/TLS, and headers) paired with Resolve AI
            and Knowledge Base fallback guidance.
          </p>
        </div>
        <div className="dark-card">
          <h3>ITSM &amp; Security</h3>
          <p>
            Includes Incident, Problem, Change, and Asset tracking, War Room timelines, CSRF and
            SSRF protection, Cloudflare Turnstile entry checks, and safe CSV exports.
          </p>
        </div>
      </div>

      <div className="band-grid" style={{ marginBottom: 28 }}>
        <div className="dark-card" id="privacy">
          <h3>Privacy Policy</h3>
          <p>
            Resolvanta requires no account, email, or personal details. Guest sessions use random
            HttpOnly cookies that expire automatically, and external AI prompts are sanitised before leaving the backend.
          </p>
        </div>
        <div className="dark-card" id="terms">
          <h3>Terms of Use</h3>
          <p>
            Resolvanta is an educational IT Service Desk and read-only public website diagnostics platform.
            Practice tickets use synthetic data, and public checks must only target authorised public websites.
          </p>
        </div>
        <div className="dark-card" id="security">
          <h3>Security Controls</h3>
          <p>
            Protected by Cloudflare Turnstile entry checks, CSRF (session-bound origin/token validation),
            SSRF protection (blocking private/internal IPs), SLA tracking, and no admin access for guests.
          </p>
        </div>
      </div>

      <p style={{ color: "var(--silver-sage)", fontSize: "0.9rem", marginBottom: 20 }}>
        &copy; 2026 Harshith &bull; Licensed under the MIT License.
      </p>

      <button type="button" className="btn-lime" onClick={() => onLaunchWorkspace("/workspace")}>
        Launch Guest Workspace
      </button>
    </div>
  );
}
