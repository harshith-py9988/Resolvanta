"use client";
import React, { useEffect, useState } from "react";
import { Activity, ArrowRight, BarChart3, ShieldAlert, Ticket } from "lucide-react";
import { apiRequest } from "../api";
import StatusBadge from "../components/StatusBadge";
import { navigate } from "../router";

export default function DashboardPage({ onOpenIncidents }) {
  const [data, setData] = useState(null);
  const [cmd, setCmd] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      apiRequest("/api/analytics/dashboard"),
      apiRequest("/api/operations/command-center").catch(() => null),
    ])
      .then(([dash, cc]) => {
        setData(dash);
        setCmd(cc);
      })
      .catch((err) => setError(err.message));
  }, []);

  if (error) return <div className="alert-error">{error}</div>;
  if (!data) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 16 }} aria-busy="true" aria-label="Loading Operations Command Center">
        <div className="kpi-grid" style={{ marginBottom: 0 }}>
          {[1, 2, 3, 4].map((n) => (
            <div className="skeleton-card" key={n}>
              <div className="skeleton-line" style={{ width: "55%" }} />
              <div className="skeleton-line" style={{ width: "35%", height: 22, marginBottom: 0 }} />
            </div>
          ))}
        </div>
        <div className="skeleton-card">
          <div className="skeleton-line" style={{ width: "30%" }} />
          <div className="skeleton-line" style={{ width: "90%" }} />
          <div className="skeleton-line" style={{ width: "75%", marginBottom: 0 }} />
        </div>
      </div>
    );
  }

  const activeCount = cmd?.kpis?.active_incidents ?? (data.open_incidents + data.assigned_incidents + data.in_progress_incidents);
  const criticalCount = cmd?.kpis?.critical_incidents ?? 0;
  const slaWarnings = cmd?.kpis?.sla_warnings ?? data.overdue_incidents;

  const primaryKpis = [
    { label: "Active / Open", value: activeCount, accent: "indigo" },
    { label: "Critical / Major", value: criticalCount, accent: criticalCount > 0 ? "danger" : "emerald", danger: criticalCount > 0 },
    { label: "SLA Warnings", value: slaWarnings, accent: slaWarnings > 0 ? "danger" : "emerald", danger: slaWarnings > 0 },
    { label: "SLA Compliance", value: `${data.sla_compliance_pct}%`, accent: "emerald" },
  ];

  const secondaryTelemetry = [
    { label: "Total Tickets", value: data.total_incidents },
    { label: "Services Up", value: cmd ? `${cmd.kpis.services_up}/${cmd.kpis.services_total}` : "0/0" },
    { label: "Open Tasks", value: cmd?.kpis?.pending_approvals ?? 0 },
    { label: "Diagnostic Runs", value: cmd?.kpis?.recent_investigations ?? 0 },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <section className="ops-hero-banner">
        <div>
          <div className="mono" style={{ fontSize: "0.74rem", color: "#B9B2F5", letterSpacing: "0.06em" }}>
            OPERATIONS COMMAND CENTER
          </div>
          <h2 style={{ margin: "4px 0 6px", fontSize: "1.4rem", color: "#F7F6FC" }}>
            {activeCount} active tickets across your isolated service desk
          </h2>
          <p style={{ margin: 0, fontSize: "0.88rem", color: "#D4D2EA", maxWidth: 620 }}>
            Monitor SLA health, triage queues, inspect public websites, and review live operational telemetry.
          </p>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          <button type="button" className="btn-lime" onClick={onOpenIncidents}>
            <Ticket size={15} /> Open Ticket Queue
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => navigate("/workspace/diagnostics")}>
            <Activity size={15} /> Run Diagnostics
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => navigate("/workspace/analytics")}>
            <BarChart3 size={15} /> Analytics
          </button>
        </div>
      </section>

      <div className="kpi-grid" style={{ marginBottom: 0 }}>
        {primaryKpis.map((item) => (
          <div className={`kpi-card kpi-accent-${item.accent}`} key={item.label}>
            <div className="kpi-label">{item.label}</div>
            <div className="kpi-value" style={item.danger ? { color: "var(--danger)" } : undefined}>
              {item.value}
            </div>
          </div>
        ))}
      </div>

      <div className="telemetry-strip">
        {secondaryTelemetry.map((t) => (
          <div key={t.label} className="telemetry-pill">
            <span style={{ color: "var(--text-muted)" }}>{t.label}</span>
            <strong className="mono">{t.value}</strong>
          </div>
        ))}
      </div>

      {cmd && (
        <div className="ops-bento-grid">
          <div className="card">
            <div className="toolbar" style={{ marginBottom: 10 }}>
              <h2 style={{ margin: 0, fontSize: "1rem" }}>Service Availability</h2>
              <button type="button" className="btn btn-secondary" onClick={() => navigate("/workspace/ops")}>
                Service Ops <ArrowRight size={14} />
              </button>
            </div>
            <div className="table-wrap" tabIndex={0}>
              <table>
                <thead><tr><th>Service</th><th>Status</th><th>Latency</th></tr></thead>
                <tbody>
                  {(cmd.service_health || []).length === 0 ? (
                    <tr><td colSpan={3} style={{ color: "var(--text-muted)", fontSize: "0.84rem" }}>No monitored services configured.</td></tr>
                  ) : (cmd.service_health || []).map((s) => (
                    <tr key={s.service_key}>
                      <td style={{ fontSize: "0.84rem" }}>{s.name}</td>
                      <td>
                        <span className={`badge ${s.status === "Up" ? "badge-resolved" : s.status === "Down" ? "badge-critical" : "badge-closed"}`}>
                          {s.status}
                        </span>
                      </td>
                      <td className="mono">{s.last_latency_ms != null ? `${s.last_latency_ms}ms` : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div className="toolbar" style={{ marginBottom: 0 }}>
              <h2 style={{ margin: 0, fontSize: "1rem" }}>AI &amp; Live Investigations</h2>
              <button type="button" className="btn btn-secondary" onClick={() => navigate("/workspace/diagnostics")}>
                Diagnostics
              </button>
            </div>
            <div className="mono" style={{ fontSize: "0.8rem", color: "var(--text-secondary)", padding: "8px 10px", borderRadius: 8, background: "var(--bg-page)", border: "1px solid var(--border-color)" }}>
              AI Provider: <strong>{cmd.ai_provider_status?.active_provider || "local"}</strong> ({cmd.ai_provider_status?.mode || "Local KB"})
            </div>
            <div>
              <strong style={{ fontSize: "0.86rem", display: "inline-flex", alignItems: "center", gap: 6 }}>
                <ShieldAlert size={14} color="#6156C8" /> SLA Warnings &amp; Critical Incidents
              </strong>
              {(cmd.sla_warning_list || []).length === 0 && (cmd.critical_list || []).length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: "0.84rem", margin: "4px 0" }}>No active SLA warnings or critical outages.</p>
              ) : (
                <ul style={{ margin: "6px 0", paddingLeft: 18, fontSize: "0.84rem" }}>
                  {(cmd.critical_list || []).map((c) => (
                    <li key={`c-${c.id}`}><strong>{c.ticket_number}</strong> ({c.priority}): {c.title}</li>
                  ))}
                  {(cmd.sla_warning_list || []).map((w) => (
                    <li key={`w-${w.id}`}><strong>{w.ticket_number}</strong> — {w.breached ? "SLA Breached" : "SLA Warning"}</li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <strong style={{ fontSize: "0.86rem" }}>Recent Diagnostic Runs</strong>
              {(cmd.recent_investigations || []).length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: "0.84rem", margin: "4px 0" }}>No recent investigations yet.</p>
              ) : (
                <ul style={{ margin: "6px 0", paddingLeft: 18, fontSize: "0.84rem" }}>
                  {cmd.recent_investigations.slice(0, 3).map((r) => (
                    <li key={r.run_id}><span className="mono">{r.run_id}</span> — {r.target} ({r.status}, {r.duration_ms}ms)</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}

      <div className="card">
        <div className="toolbar" style={{ marginBottom: 10 }}>
          <h2 style={{ margin: 0, fontSize: "1.05rem" }}>Recent Operational &amp; Incident Activity</h2>
          <button type="button" className="btn" onClick={onOpenIncidents}>
            View All Incidents
          </button>
        </div>
        {data.recent_activity.length === 0 ? (
          <p style={{ color: "var(--text-muted)" }}>No recent activity recorded yet.</p>
        ) : (
          <div className="table-wrap" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th>Ticket</th>
                  <th>Action</th>
                  <th>Status</th>
                  <th className="hide-md">Actor</th>
                  <th>Details</th>
                  <th className="hide-md">Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_activity.map((act) => (
                  <tr key={act.id}>
                    <td><strong>{act.ticket_number}</strong></td>
                    <td>{act.action}</td>
                    <td><StatusBadge value={act.to_status} /></td>
                    <td className="hide-md">{act.actor_name}</td>
                    <td>{act.note}</td>
                    <td className="hide-md">{new Date(act.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
