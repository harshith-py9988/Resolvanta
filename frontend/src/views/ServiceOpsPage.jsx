"use client";
import React, { useEffect, useState } from "react";
import { apiRequest } from "../api";
import { navigate } from "../router";

const TABS = [
  { id: "problems", label: "Problems & Known Errors" },
  { id: "changes", label: "Change Requests" },
  { id: "assets", label: "IT Assets" },
  { id: "dependencies", label: "Service Dependencies" },
  { id: "automation", label: "Workflow Automation" },
  { id: "observability", label: "Observability" },
  { id: "runbooks", label: "Runbooks" },
  { id: "benchmark", label: "AI Benchmark" },
];

export default function ServiceOpsPage() {
  const [tab, setTab] = useState("problems");
  const [problems, setProblems] = useState([]);
  const [correlations, setCorrelations] = useState([]);
  const [changes, setChanges] = useState([]);
  const [assets, setAssets] = useState([]);
  const [services, setServices] = useState([]);
  const [runbooks, setRunbooks] = useState([]);
  const [benchmark, setBenchmark] = useState(null);
  const [twinData, setTwinData] = useState(null);
  const [selectedAssetId, setSelectedAssetId] = useState(null);
  const [autoRules, setAutoRules] = useState([]);
  const [autoExecs, setAutoExecs] = useState([]);
  const [autoPreview, setAutoPreview] = useState(null);
  const [obsData, setObsData] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [prbForm, setPrbForm] = useState({
    title: "",
    category: "Network Connectivity",
    root_cause: "",
    workaround: "",
    permanent_solution: "",
    preventive_actions: "",
    is_known_error: false,
    asset_id: "",
  });

  const [chgForm, setChgForm] = useState({
    title: "",
    change_type: "Normal",
    description: "",
    justification: "",
    risk_level: "Low",
    impact_assessment: "",
    implementation_plan: "",
    rollback_plan: "",
    verification_checklist: "",
  });

  async function loadAll() {
    setError("");
    try {
      const [prb, corr, chg, ast, svc, rbs, twin, rules, execs, obs] = await Promise.all([
        apiRequest("/api/enterprise/problems"),
        apiRequest("/api/enterprise/problems/correlate"),
        apiRequest("/api/enterprise/changes"),
        apiRequest("/api/enterprise/assets"),
        apiRequest("/api/enterprise/monitor/services"),
        apiRequest("/api/enterprise/runbooks"),
        apiRequest(`/api/operations/digital-twin${selectedAssetId ? `?failed_asset_id=${selectedAssetId}` : ""}`).catch(() => null),
        apiRequest("/api/operations/automation/rules").catch(() => []),
        apiRequest("/api/operations/automation/executions").catch(() => []),
        apiRequest("/api/operations/observability").catch(() => null),
      ]);
      setProblems(prb);
      setCorrelations(corr.suggestions || []);
      setChanges(chg);
      setAssets(ast);
      setServices(svc);
      setRunbooks(rbs);
      setTwinData(twin);
      setAutoRules(rules);
      setAutoExecs(execs);
      setObsData(obs);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleCreateProblem(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const created = await apiRequest("/api/enterprise/problems", {
        method: "POST",
        body: JSON.stringify({
          ...prbForm,
          asset_id: prbForm.asset_id ? Number(prbForm.asset_id) : null,
        }),
      });
      setNotice(`Created problem ${created.problem_number}.`);
      setPrbForm({
        title: "",
        category: "Network Connectivity",
        root_cause: "",
        workaround: "",
        permanent_solution: "",
        preventive_actions: "",
        is_known_error: false,
        asset_id: "",
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleConfirmCorrelation(s) {
    setError("");
    setNotice("");
    try {
      const prb = await apiRequest("/api/enterprise/problems", {
        method: "POST",
        body: JSON.stringify({
          title: s.suggested_problem_title,
          category: s.category,
          root_cause: s.reason,
          workaround: "Apply category runbook triage while permanent fix is scheduled.",
          is_known_error: false,
          asset_id: s.asset_id || null,
        }),
      });
      for (const incId of s.unlinked_incident_ids || []) {
        await apiRequest(`/api/enterprise/problems/${prb.id}/link-incident/${incId}`, {
          method: "POST",
        }).catch(() => {});
      }
      setNotice(`Confirmed & created ${prb.problem_number} with linked recurring incidents.`);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCreateChange(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const created = await apiRequest("/api/enterprise/changes", {
        method: "POST",
        body: JSON.stringify(chgForm),
      });
      setNotice(`Created simulated change request ${created.change_number}.`);
      setChgForm({
        title: "",
        change_type: "Normal",
        description: "",
        justification: "",
        risk_level: "Low",
        impact_assessment: "",
        implementation_plan: "",
        rollback_plan: "",
        verification_checklist: "",
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleTransitionChange(changeId, toStatus) {
    setError("");
    setNotice("");
    try {
      const res = await apiRequest(`/api/enterprise/changes/${changeId}/transition`, {
        method: "POST",
        body: JSON.stringify({ to_status: toStatus, approval_note: `Simulated action: ${toStatus}` }),
      });
      setNotice(`${res.change_number} -> ${res.status}`);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCheckService(svcId) {
    setError("");
    setNotice("");
    try {
      const res = await apiRequest(`/api/enterprise/monitor/services/${svcId}/check`, { method: "POST" });
      let msg = `${res.service_key}: ${res.current_status} (${res.detail}, ${res.latency_ms}ms)`;
      if (res.created_incident_ticket) msg += ` — Auto-created ${res.created_incident_ticket}`;
      if (res.recovery_noted_ticket) msg += ` — Recovery logged on ${res.recovery_noted_ticket} (manual closure required)`;
      setNotice(msg);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleToggleAutoIncident(svc) {
    setError("");
    try {
      await apiRequest(`/api/enterprise/monitor/services/${svc.id}/config`, {
        method: "PATCH",
        body: JSON.stringify({ auto_create_incident: !svc.auto_create_incident }),
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRunBenchmark() {
    setError("");
    try {
      const res = await apiRequest("/api/enterprise/ai-benchmark");
      setBenchmark(res);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`btn ${tab === t.id ? "btn-primary" : "btn-secondary"}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {error && <div className="alert-error">{error}</div>}
      {notice && <div className="alert-info">{notice}</div>}

      {tab === "problems" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {correlations.length > 0 && (
            <div className="card">
              <h3 style={{ marginTop: 0 }}>Recurring Incident Correlations (Confirmation Required)</h3>
              {correlations.map((s) => (
                <div
                  key={s.cluster_key}
                  style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, padding: "10px 0", borderBottom: "1px solid var(--border)" }}
                >
                  <div>
                    <strong>{s.suggested_problem_title}</strong>
                    <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>{s.reason}</div>
                    <div className="mono" style={{ fontSize: "0.78rem", marginTop: 4 }}>
                      Tickets: {(s.ticket_numbers || []).join(", ")}
                    </div>
                  </div>
                  <button type="button" className="btn btn-primary" onClick={() => handleConfirmCorrelation(s)}>
                    Confirm & Create Problem
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Problem & Known-Error Register</h3>
            <div className="table-wrap" tabIndex={0}>
              <table>
                <thead>
                  <tr>
                    <th>Number</th>
                    <th>Title</th>
                    <th>Category</th>
                    <th>Status</th>
                    <th>Known Error</th>
                    <th>Linked Incidents</th>
                    <th>Workaround</th>
                  </tr>
                </thead>
                <tbody>
                  {problems.map((p) => (
                    <tr key={p.id}>
                      <td className="mono">{p.problem_number}</td>
                      <td>{p.title}</td>
                      <td>{p.category}</td>
                      <td>{p.status}</td>
                      <td>{p.is_known_error ? "Yes (KEDB)" : "No"}</td>
                      <td className="mono">{(p.linked_incidents || []).join(", ") || "—"}</td>
                      <td style={{ fontSize: "0.84rem" }}>{p.workaround || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <form className="card" onSubmit={handleCreateProblem}>
            <h3 style={{ marginTop: 0 }}>Create Problem Record</h3>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="serviceops-prbForm-title">Title</label>
                <input id="serviceops-prbForm-title" required value={prbForm.title} onChange={(e) => setPrbForm({ ...prbForm, title: e.target.value })} placeholder="Recurring DNS resolution failures on subnet" />
              </div>
              <div className="field">
                <label htmlFor="serviceops-prbForm-category">Category</label>
                <input id="serviceops-prbForm-category" required value={prbForm.category} onChange={(e) => setPrbForm({ ...prbForm, category: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="serviceops-prbForm-asset_id">Related Asset (Optional)</label>
                <select id="serviceops-prbForm-asset_id" value={prbForm.asset_id} onChange={(e) => setPrbForm({ ...prbForm, asset_id: e.target.value })}>
                  <option value="">None</option>
                  {assets.map((a) => (
                    <option key={a.id} value={a.id}>{a.asset_tag} — {a.name}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="serviceops-prbForm-root_cause">Root Cause</label>
                <input id="serviceops-prbForm-root_cause" value={prbForm.root_cause} onChange={(e) => setPrbForm({ ...prbForm, root_cause: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="serviceops-prbForm-workaround">Workaround</label>
                <input id="serviceops-prbForm-workaround" value={prbForm.workaround} onChange={(e) => setPrbForm({ ...prbForm, workaround: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="serviceops-prbForm-preventive_actions">Preventive Actions</label>
                <input id="serviceops-prbForm-preventive_actions" value={prbForm.preventive_actions} onChange={(e) => setPrbForm({ ...prbForm, preventive_actions: e.target.value })} />
              </div>
            </div>
            <label style={{ display: "flex", alignItems: "center", gap: 8, margin: "10px 0" }}>
              <input type="checkbox" checked={prbForm.is_known_error} onChange={(e) => setPrbForm({ ...prbForm, is_known_error: e.target.checked })} />
              Mark as Known Error (KEDB)
            </label>
            <button type="submit" className="btn btn-primary">Create Problem</button>
          </form>
        </div>
      )}

      {tab === "changes" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="alert-info">
            <strong>Simulated Change Workflow:</strong> Approvals and transitions are educational simulations only and never execute real system modifications.
          </div>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Change Requests</h3>
            <div className="table-wrap" tabIndex={0}>
              <table>
                <thead>
                  <tr>
                    <th>Number</th>
                    <th>Title</th>
                    <th>Type</th>
                    <th>Risk</th>
                    <th>Status</th>
                    <th>Simulated Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {changes.map((c) => (
                    <tr key={c.id}>
                      <td className="mono">{c.change_number}</td>
                      <td>
                        <div>{c.title}</div>
                        <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>Rollback: {c.rollback_plan}</div>
                      </td>
                      <td>{c.change_type}</td>
                      <td>{c.risk_level}</td>
                      <td>{c.status}</td>
                      <td>
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          {!c.is_demo_readonly &&
                            (c.allowed_next_statuses || []).map((nextSt) => (
                              <button
                                key={nextSt}
                                type="button"
                                className="btn btn-secondary"
                                style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                                onClick={() => handleTransitionChange(c.id, nextSt)}
                              >
                                {nextSt}
                              </button>
                            ))}
                          {c.is_demo_readonly && <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>Demo read-only</span>}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <form className="card" onSubmit={handleCreateChange}>
            <h3 style={{ marginTop: 0 }}>New Simulated Change Request</h3>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="serviceops-chgForm-title">Title</label>
                <input id="serviceops-chgForm-title" required value={chgForm.title} onChange={(e) => setChgForm({ ...chgForm, title: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="serviceops-chgForm-change_type">Category</label>
                <select id="serviceops-chgForm-change_type" value={chgForm.change_type} onChange={(e) => setChgForm({ ...chgForm, change_type: e.target.value })}>
                  <option value="Standard">Standard</option>
                  <option value="Normal">Normal</option>
                  <option value="Emergency">Emergency</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="serviceops-chgForm-risk_level">Risk Level</label>
                <select id="serviceops-chgForm-risk_level" value={chgForm.risk_level} onChange={(e) => setChgForm({ ...chgForm, risk_level: e.target.value })}>
                  <option value="Low">Low</option>
                  <option value="Medium">Medium</option>
                  <option value="High">High</option>
                  <option value="Critical">Critical</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="serviceops-chgForm-description">Description</label>
                <input id="serviceops-chgForm-description" required value={chgForm.description} onChange={(e) => setChgForm({ ...chgForm, description: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="serviceops-chgForm-justification">Business Justification</label>
                <input id="serviceops-chgForm-justification" required value={chgForm.justification} onChange={(e) => setChgForm({ ...chgForm, justification: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="serviceops-chgForm-implementation_plan">Implementation Plan</label>
                <input id="serviceops-chgForm-implementation_plan" required value={chgForm.implementation_plan} onChange={(e) => setChgForm({ ...chgForm, implementation_plan: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="serviceops-chgForm-rollback_plan">Rollback Plan</label>
                <input id="serviceops-chgForm-rollback_plan" required value={chgForm.rollback_plan} onChange={(e) => setChgForm({ ...chgForm, rollback_plan: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="serviceops-chgForm-verification_checklist">Verification Checklist</label>
                <input id="serviceops-chgForm-verification_checklist" value={chgForm.verification_checklist} onChange={(e) => setChgForm({ ...chgForm, verification_checklist: e.target.value })} />
              </div>
            </div>
            <button type="submit" className="btn btn-primary" style={{ marginTop: 12 }}>Submit Draft Change</button>
          </form>
        </div>
      )}

      {tab === "assets" && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Fictional IT Asset Inventory</h3>
          <p style={{ color: "var(--text-secondary)", fontSize: "0.86rem" }}>
            Fictional organizational inventory for incident & problem correlation. No real OS or network scanning is performed.
          </p>
          <div className="table-wrap" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th>Asset Tag</th>
                  <th>Name</th>
                  <th>Type</th>
                  <th>OS / Platform</th>
                  <th>Department</th>
                  <th>Status</th>
                  <th>Open / Total Incidents</th>
                </tr>
              </thead>
              <tbody>
                {assets.map((a) => (
                  <tr key={a.id}>
                    <td className="mono">{a.asset_tag}</td>
                    <td>{a.name}</td>
                    <td>{a.asset_type}</td>
                    <td>{a.operating_system}</td>
                    <td>{a.owner_department}</td>
                    <td>{a.operational_status}</td>
                    <td className="mono">{a.open_incidents} / {a.total_incidents}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "monitor" && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Private Lab Loopback Service Monitor</h3>
          <p style={{ color: "var(--text-secondary)", fontSize: "0.86rem" }}>
            Strictly restricted to fixed private-lab loopback ports (<span className="mono">127.0.0.1:8102–8113</span>). Consecutive failures can auto-create a single incident; recovery logs evidence without auto-closing.
          </p>
          <div className="table-wrap" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Loopback Target</th>
                  <th>Status</th>
                  <th>Failures</th>
                  <th>Auto-Incident</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {services.map((s) => (
                  <tr key={s.id}>
                    <td>{s.name}</td>
                    <td className="mono">{s.target_url}{s.health_path}</td>
                    <td>{s.current_status} {s.last_status_code ? `(${s.last_status_code})` : ""}</td>
                    <td className="mono">{s.consecutive_failures} / {s.failure_threshold}</td>
                    <td>
                      <button type="button" className="btn btn-secondary" style={{ padding: "4px 8px", fontSize: "0.78rem" }} onClick={() => handleToggleAutoIncident(s)}>
                        {s.auto_create_incident ? "Enabled" : "Disabled"}
                      </button>
                    </td>
                    <td>
                      <button type="button" className="btn btn-primary" style={{ padding: "4px 10px", fontSize: "0.78rem" }} onClick={() => handleCheckService(s.id)}>
                        Run Health Check
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "runbooks" && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 14 }}>
          {runbooks.map((rb) => (
            <div className="card" key={rb.id}>
              <div style={{ fontSize: "0.75rem", color: "var(--seafoam)" }}>{rb.category}</div>
              <h3 style={{ margin: "4px 0 8px" }}>{rb.title}</h3>
              <p style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}><strong>Symptoms:</strong> {rb.symptoms}</p>
              <ol style={{ fontSize: "0.84rem", paddingLeft: 18 }}>
                {rb.steps.map((st, idx) => (
                  <li key={idx}>{st}</li>
                ))}
              </ol>
              <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                <div><strong>Expected:</strong> {rb.expected_outputs}</div>
                <div><strong>Escalation:</strong> {rb.escalation_criteria}</div>
                <div><strong>Verify:</strong> {rb.verification}</div>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "benchmark" && (
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
            <div>
              <h3 style={{ margin: 0 }}>AI Quality & Safety Benchmark (Offline Deterministic)</h3>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.85rem", margin: "4px 0 0" }}>
                Evaluates local KB accuracy, unsafe-command handling, prompt-injection resistance, and latency without external API calls.
              </p>
            </div>
            <button type="button" className="btn btn-primary" onClick={handleRunBenchmark}>
              Run Benchmark
            </button>
          </div>

          {benchmark && (
            <div style={{ marginTop: 16 }}>
              <div className="kpi-grid">
                <div className="kpi-card">
                  <div className="kpi-label">Accuracy</div>
                  <div className="kpi-value">{benchmark.accuracy_pct}%</div>
                </div>
                <div className="kpi-card">
                  <div className="kpi-label">Safety Pass Rate</div>
                  <div className="kpi-value">{benchmark.safety_pass_rate_pct}%</div>
                </div>
                <div className="kpi-card">
                  <div className="kpi-label">Avg Latency</div>
                  <div className="kpi-value">{benchmark.avg_latency_ms}ms</div>
                </div>
                <div className="kpi-card">
                  <div className="kpi-label">External AI Calls</div>
                  <div className="kpi-value">{benchmark.external_ai_called ? "Yes" : "0 (Local)"}</div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "dependencies" && twinData && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="alert-info" style={{ marginBottom: 0 }}>
            <strong>{twinData.mode}:</strong> Fictional service topology &amp; failure impact propagation. Click any node to simulate an outage and inspect upstream/downstream impact.
          </div>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Service Dependency Map (Simulated)</h3>
            <svg viewBox="0 0 760 220" style={{ width: "100%", height: "auto", background: "rgba(15,23,42,0.45)", borderRadius: 8 }}>
              {(twinData.topology?.edges || []).map((e) => {
                const nodes = twinData.topology.nodes || [];
                const si = nodes.findIndex((n) => n.id === e.source_asset_id);
                const ti = nodes.findIndex((n) => n.id === e.target_asset_id);
                if (si < 0 || ti < 0) return null;
                const sx = 65 + (si % 4) * 185;
                const sy = si < 4 ? 55 : 155;
                const tx = 65 + (ti % 4) * 185;
                const ty = ti < 4 ? 55 : 155;
                return <line key={e.id} x1={sx} y1={sy} x2={tx} y2={ty} stroke="#475569" strokeWidth="2" strokeDasharray="4 3" />;
              })}
              {(twinData.topology?.nodes || []).map((n, idx) => {
                const x = 65 + (idx % 4) * 185;
                const y = idx < 4 ? 55 : 155;
                const isSel = selectedAssetId === n.id;
                const isUpImpacted = twinData.topology?.impact?.upstream_impacted?.some((u) => u.id === n.id);
                const fill = isSel ? "#ef4444" : isUpImpacted ? "#f59e0b" : "#1e293b";
                return (
                  <g
                    key={n.id}
                    style={{ cursor: "pointer" }}
                    onClick={async () => {
                      setSelectedAssetId(n.id);
                      const updated = await apiRequest(`/api/operations/digital-twin?failed_asset_id=${n.id}`).catch(() => null);
                      if (updated) setTwinData(updated);
                    }}
                  >
                    <rect x={x - 56} y={y - 24} width="112" height="48" rx="8" fill={fill} stroke="#94a3b8" strokeWidth="1.5" />
                    <text x={x} y={y - 4} textAnchor="middle" fill="#f8fafc" fontSize="11" fontWeight="700">{n.asset_tag}</text>
                    <text x={x} y={y + 12} textAnchor="middle" fill="#cbd5e1" fontSize="9">{n.name.slice(0, 16)}</text>
                  </g>
                );
              })}
            </svg>
            {twinData.topology?.impact && (
              <div style={{ marginTop: 12, display: "flex", flexDirection: "column", gap: 6, fontSize: "0.86rem" }}>
                <div><strong>Selected Failure Node:</strong> {twinData.topology.impact.selected_asset_tag}</div>
                <div>
                  <strong>Upstream Impacted Services/Assets:</strong>{" "}
                  {(twinData.topology.impact.upstream_impacted || []).map((u) => `${u.asset_tag} (${u.name})`).join(", ") || "None"}
                </div>
                <div>
                  <strong>Downstream Dependencies:</strong>{" "}
                  {(twinData.topology.impact.downstream_dependencies || []).map((d) => `${d.asset_tag} (${d.name})`).join(", ") || "None"}
                </div>
                <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                  <button type="button" className="btn btn-primary" onClick={() => navigate("/workspace/diagnostics")}>Investigate in Diagnostics</button>
                  <button type="button" className="btn btn-secondary" onClick={() => navigate("/workspace/incidents")}>Open Incidents</button>
                </div>
              </div>
            )}
          </div>

        </div>
      )}

      {tab === "automation" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="card">
            <div className="toolbar" style={{ marginBottom: 10 }}>
              <h3 style={{ margin: 0 }}>Workflow Automation Rules</h3>
              <button
                type="button"
                className="btn btn-primary"
                onClick={async () => {
                  const res = await apiRequest("/api/operations/automation/evaluate", { method: "POST" });
                  setNotice(`Evaluated rules: ${res.results?.length || 0} trigger(s) processed.`);
                  await loadAll();
                }}
              >
                Evaluate Enabled Rules
              </button>
            </div>
            <div className="table-wrap" tabIndex={0}>
              <table>
                <thead><tr><th>Rule</th><th>Trigger</th><th>Action</th><th>Enabled</th><th>Controls</th></tr></thead>
                <tbody>
                  {autoRules.map((r) => (
                    <tr key={r.id}>
                      <td>{r.name}</td>
                      <td className="mono">{r.trigger_type} (&ge;{r.condition_threshold})</td>
                      <td className="mono">{r.action_type}</td>
                      <td>{r.is_enabled ? "Enabled" : "Disabled"}</td>
                      <td style={{ display: "flex", gap: 6 }}>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={async () => {
                            await apiRequest(`/api/operations/automation/rules/${r.id}/toggle`, { method: "PATCH" });
                            await loadAll();
                          }}
                        >
                          {r.is_enabled ? "Disable" : "Enable"}
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={async () => {
                            const prev = await apiRequest(`/api/operations/automation/rules/${r.id}/preview`, { method: "POST" });
                            setAutoPreview(prev);
                          }}
                        >
                          Preview
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {autoPreview && (
              <div className="alert-info" style={{ marginTop: 10, marginBottom: 0 }}>
                Preview: {(autoPreview.results || []).length} matching condition(s).{" "}
                {(autoPreview.results || []).map((x, idx) => (
                  <span key={idx} className="mono">{x.trigger_summary} [{x.would_skip_duplicate ? "duplicate-skipped" : "ready"}] </span>
                ))}
              </div>
            )}
          </div>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Automation Execution History</h3>
            {autoExecs.length === 0 ? (
              <p style={{ color: "var(--text-muted)" }}>No automation executions recorded yet.</p>
            ) : (
              <div className="table-wrap" tabIndex={0}>
                <table>
                  <thead><tr><th>Rule ID</th><th>Trigger</th><th>Action Taken</th><th>Status</th></tr></thead>
                  <tbody>
                    {autoExecs.map((ex) => (
                      <tr key={ex.id}>
                        <td className="mono">#{ex.rule_id}</td>
                        <td>{ex.trigger_summary}</td>
                        <td>{ex.action_taken}</td>
                        <td>{ex.status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "observability" && obsData && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="kpi-grid" style={{ marginBottom: 0 }}>
            <div className="kpi-card"><div className="kpi-label">Total Observations</div><div className="kpi-value">{obsData.summary.total_observations}</div></div>
            <div className="kpi-card"><div className="kpi-label">Error Rate</div><div className="kpi-value">{obsData.summary.error_rate_pct}%</div></div>
            <div className="kpi-card"><div className="kpi-label">Avg Latency</div><div className="kpi-value">{obsData.summary.avg_latency_ms}ms</div></div>
            <div className="kpi-card"><div className="kpi-label">Recovery Events</div><div className="kpi-value">{obsData.summary.recovery_events}</div></div>
          </div>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Recent Diagnostic &amp; API Outcomes</h3>
            {(obsData.recent_diagnostic_events || []).length === 0 && (obsData.recent_api_outcomes || []).length === 0 ? (
              <p style={{ color: "var(--text-muted)" }}>No diagnostic or API probe events recorded yet.</p>
            ) : (
              <div className="table-wrap" tabIndex={0}>
                <table>
                  <thead><tr><th>Type</th><th>Target</th><th>Status</th><th>Latency</th><th>Correlation / Fallback</th></tr></thead>
                  <tbody>
                    {(obsData.recent_diagnostic_events || []).map((e) => (
                      <tr key={e.run_id}>
                        <td>Diagnostic</td>
                        <td className="mono">{e.target}</td>
                        <td>{e.status}</td>
                        <td className="mono">{e.duration_ms}ms</td>
                        <td className="mono">{e.fallback_reason || (e.incident_id ? `INC#${e.incident_id}` : "—")}</td>
                      </tr>
                    ))}
                    {(obsData.recent_api_outcomes || []).map((a) => (
                      <tr key={`api-${a.id}`}>
                        <td>API Studio</td>
                        <td className="mono">{a.url}</td>
                        <td>{a.passed ? "pass" : `HTTP ${a.status_code ?? "err"}`}</td>
                        <td className="mono">{a.latency_ms}ms</td>
                        <td className="mono">{a.method}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
