"use client";
import React, { useEffect, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiRequest } from "../api";

export default function AnalyticsPage() {
  const [data, setData] = useState(null);
  const [predictive, setPredictive] = useState(null);
  const [daysFilter, setDaysFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const params = new URLSearchParams();
    if (daysFilter) params.set("days", daysFilter);
    if (priorityFilter) params.set("priority", priorityFilter);
    const qs = params.toString() ? `?${params.toString()}` : "";
    Promise.all([
      apiRequest(`/api/analytics/overview${qs}`),
      apiRequest("/api/intelligence/predictive-analytics").catch(() => null),
    ])
      .then(([ov, pred]) => {
        setData(ov);
        setPredictive(pred);
      })
      .catch((err) => setError(err.message));
  }, [daysFilter, priorityFilter]);

  if (error) return <div className="alert-error">{error}</div>;
  if (!data) return <div className="card">Loading analytics...</div>;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="toolbar" style={{ marginBottom: 0, flexWrap: "wrap", gap: 10 }}>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <select className="select" value={daysFilter} onChange={(e) => setDaysFilter(e.target.value)} aria-label="Period filter">
            <option value="">All Time</option>
            <option value="7">Last 7 Days</option>
            <option value="30">Last 30 Days</option>
            <option value="90">Last 90 Days</option>
          </select>
          <select className="select" value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)} aria-label="Priority filter">
            <option value="">All Priorities</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>
          {data.period_comparison && (
            <span className="badge badge-resolved">
              vs prior {data.period_comparison.days}d: {data.period_comparison.delta >= 0 ? `+${data.period_comparison.delta}` : data.period_comparison.delta}
            </span>
          )}
        </div>
        <a
          href="/api/analytics/export.csv"
          className="btn btn-primary"
          download="resolvanta_incidents_analytics.csv"
        >
          Export CSV (Excel / Power BI)
        </a>
      </div>

      <div className="kpi-grid" style={{ marginBottom: 0 }}>
        <div className="kpi-card">
          <div className="kpi-label">Total Incidents</div>
          <div className="kpi-value">{data.total_incidents}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Resolution Rate</div>
          <div className="kpi-value">{data.resolution_rate_pct}%</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">MTTR (Avg Resolution)</div>
          <div className="kpi-value">{data.mttr_hours ?? data.avg_resolution_hours}h</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">SLA Compliance</div>
          <div className="kpi-value">{data.sla_compliance_pct}%</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">SLA Breaches</div>
          <div className="kpi-value" style={data.sla_breaches > 0 ? { color: "var(--danger)" } : undefined}>
            {data.sla_breaches ?? 0}
          </div>
        </div>
      </div>

      <div className="kpi-grid" style={{ marginBottom: 0 }}>
        <div className="kpi-card">
          <div className="kpi-label">MTTA</div>
          <div className="kpi-value">{data.mtta_minutes != null ? `${data.mtta_minutes}m` : "Unavailable"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">FCR Rate</div>
          <div className="kpi-value">{data.fcr_rate_pct != null ? `${data.fcr_rate_pct}%` : "Unavailable"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Reopen Rate</div>
          <div className="kpi-value">{data.reopen_rate_pct != null ? `${data.reopen_rate_pct}%` : "Unavailable"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Problem Resolution</div>
          <div className="kpi-value">{data.problem_resolution_rate_pct != null ? `${data.problem_resolution_rate_pct}%` : "Unavailable"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Change Success</div>
          <div className="kpi-value">{data.change_success_rate_pct != null ? `${data.change_success_rate_pct}%` : "Unavailable"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Monitor Availability</div>
          <div className="kpi-value">{data.monitored_service_availability_pct != null ? `${data.monitored_service_availability_pct}%` : "Unavailable"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">KB Coverage</div>
          <div className="kpi-value">{data.kb_coverage_pct != null ? `${data.kb_coverage_pct}%` : "Unavailable"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Investigation Success</div>
          <div className="kpi-value">{data.investigation_success_rate_pct != null ? `${data.investigation_success_rate_pct}%` : "Unavailable"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Mean Diagnose Time</div>
          <div className="kpi-value">{data.mean_diagnose_ms != null ? `${data.mean_diagnose_ms}ms` : "Unavailable"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Recovery Success</div>
          <div className="kpi-value">{data.recovery_success_rate_pct != null ? `${data.recovery_success_rate_pct}%` : "Unavailable"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Local Fallback Freq</div>
          <div className="kpi-value">{data.local_fallback_frequency_pct != null ? `${data.local_fallback_frequency_pct}%` : "Unavailable"}</div>
        </div>
      </div>

      <div className="form-grid">
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Tickets by Category</h3>
          <div style={{ width: "100%", height: 220 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_category || []}>
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#6156C8" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Tickets by Priority</h3>
          <div style={{ width: "100%", height: 220 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_priority || []}>
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#16866D" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="form-grid">
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Incidents by Category</h3>
          <div className="table-wrap" tabIndex={0}>
            <table>
              <thead>
                <tr><th>Category</th><th>Count</th></tr>
              </thead>
              <tbody>
                {data.by_category.map((row) => (
                  <tr key={row.name}><td>{row.name}</td><td>{row.count}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0 }}>Incidents by Priority</h3>
          <div className="table-wrap" tabIndex={0}>
            <table>
              <thead>
                <tr><th>Priority</th><th>Count</th></tr>
              </thead>
              <tbody>
                {data.by_priority.map((row) => (
                  <tr key={row.name}><td>{row.name}</td><td>{row.count}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0 }}>Monthly Trends</h3>
          <div className="table-wrap" tabIndex={0}>
            <table>
              <thead>
                <tr><th>Month</th><th>Incidents</th></tr>
              </thead>
              <tbody>
                {data.monthly_trends.map((row) => (
                  <tr key={row.month}><td>{row.month}</td><td>{row.count}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0 }}>Support Engineer Performance</h3>
          <div className="table-wrap" tabIndex={0}>
            <table>
              <thead>
                <tr><th>Engineer</th><th>Assigned</th><th>Resolved</th></tr>
              </thead>
              <tbody>
                {data.engineer_performance.length === 0 ? (
                  <tr><td colSpan={3}>No assigned incidents yet.</td></tr>
                ) : (
                  data.engineer_performance.map((row) => (
                    <tr key={row.engineer}>
                      <td>{row.engineer}</td>
                      <td>{row.assigned}</td>
                      <td>{row.resolved}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {predictive && (
        <div className="card">
          <div className="toolbar" style={{ marginBottom: 10 }}>
            <h3 style={{ margin: 0 }}>Predictive Service Analytics (Statistical Estimates)</h3>
            <span className="badge badge-assigned">
              L1 Efficiency: {predictive.l1_resolution_efficiency_pct}%
            </span>
          </div>
          <div className="alert-info" style={{ fontSize: "0.82rem" }}>
            {predictive.methodology_note}
          </div>

          <div className="form-grid">
            <div>
              <h4 style={{ margin: "0 0 8px" }}>SLA Breach Risk (Active Tickets)</h4>
              <div className="table-wrap" tabIndex={0}>
                <table>
                  <thead>
                    <tr><th>Ticket</th><th>Remaining</th><th>Est. MTTR</th><th>Risk</th></tr>
                  </thead>
                  <tbody>
                    {predictive.sla_breach_risks.length === 0 ? (
                      <tr><td colSpan={4}>No active open tickets at risk.</td></tr>
                    ) : (
                      predictive.sla_breach_risks.map((r) => (
                        <tr key={r.ticket_number}>
                          <td className="mono">{r.ticket_number}</td>
                          <td>{r.remaining_hours}h</td>
                          <td>{r.estimated_cat_mttr}h</td>
                          <td><strong>{r.risk_level}</strong></td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div>
              <h4 style={{ margin: "0 0 8px" }}>Knowledge Base Coverage Gaps</h4>
              {predictive.kb_coverage_gaps.length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: "0.86rem" }}>
                  All active incident categories have published Knowledge Base coverage.
                </p>
              ) : (
                <div className="table-wrap" tabIndex={0}>
                  <table>
                    <thead>
                      <tr><th>Category</th><th>Incidents</th><th>KB Articles</th></tr>
                    </thead>
                    <tbody>
                      {predictive.kb_coverage_gaps.map((g) => (
                        <tr key={g.category}>
                          <td>{g.category}</td>
                          <td>{g.incident_count}</td>
                          <td>{g.kb_articles}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {(data.automation_outcomes || (data.root_cause_distribution || []).length > 0) && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Automation Outcomes &amp; Root Cause Distribution</h3>
          <div style={{ display: "flex", gap: 16, flexWrap: "wrap", fontSize: "0.86rem" }}>
            {data.automation_outcomes && (
              <div>
                <strong>Automation Rules:</strong> {data.automation_outcomes.executed} executed, {data.automation_outcomes.skipped_duplicate} duplicate-skipped
              </div>
            )}
            {(data.root_cause_distribution || []).length > 0 && (
              <div>
                <strong>Top Root Causes:</strong> {data.root_cause_distribution.map((r) => `${r.cause} (${r.count})`).join(" | ")}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
