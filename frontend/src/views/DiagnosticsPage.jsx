"use client";
import React, { useEffect, useRef, useState } from "react";
import { apiRequest } from "../api";

const DIAG_TABS = [
  { id: "investigate", label: "Live Investigation" },
  { id: "api_studio", label: "API Testing Studio" },
  { id: "browser", label: "Browser & Asset Check" },
  { id: "reports", label: "Investigation Reports" },
];

export default function DiagnosticsPage({ onOpenIncidents }) {
  const [tab, setTab] = useState("investigate");
  const [targets, setTargets] = useState({ public_allowlist: [], public_examples: [], private_lab_targets: [] });
  const [aiStatus, setAiStatus] = useState(null);
  const [targetMode, setTargetMode] = useState("public");
  const [url, setUrl] = useState("https://example.com");
  const [serviceKey, setServiceKey] = useState("");
  const [goal, setGoal] = useState("Diagnose availability, DNS, HTTP, and TLS health.");
  const [provider, setProvider] = useState("rule_based");
  const [model, setModel] = useState("");

  const [running, setRunning] = useState(false);
  const [runId, setRunId] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [tier, setTier] = useState("guest_passive");
  const [ownershipChallenge, setOwnershipChallenge] = useState(null);
  const [ownershipMethod, setOwnershipMethod] = useState("well_known");
  const [showOwnership, setShowOwnership] = useState(false);
  const abortRef = useRef(null);

  // API Studio state
  const [apiUrl, setApiUrl] = useState("https://jsonplaceholder.typicode.com/todos/1");
  const [apiMethod, setApiMethod] = useState("GET");
  const [apiExpectedStatus, setApiExpectedStatus] = useState(200);
  const [apiExpectedKeys, setApiExpectedKeys] = useState("userId,id,title");
  const [apiResult, setApiResult] = useState(null);
  const [apiCollections, setApiCollections] = useState([]);
  const [apiHistory, setApiHistory] = useState([]);
  const [apiColName, setApiColName] = useState("");

  // Browser Check state
  const [browserUrl, setBrowserUrl] = useState("https://example.com");
  const [browserResult, setBrowserResult] = useState(null);

  // Human Approval Center state
  const [recoveryRegistry, setRecoveryRegistry] = useState({ enabled: false, actions: [] });
  const [approvals, setApprovals] = useState([]);
  const [propActionKey, setPropActionKey] = useState("");
  const [propReason, setPropReason] = useState("Disposable lab service failed health probe; restore clean state.");

  // Investigation Reports state
  const [reports, setReports] = useState([]);
  const [selectedReport, setSelectedReport] = useState(null);

  async function loadExtras() {
    try {
      const [reg, appList, repList, cols, hist] = await Promise.all([
        apiRequest("/api/diagnostics/approvals/actions"),
        apiRequest("/api/diagnostics/approvals"),
        apiRequest("/api/diagnostics/reports"),
        apiRequest("/api/diagnostics/api-studio/collections").catch(() => []),
        apiRequest("/api/diagnostics/api-studio/history").catch(() => []),
      ]);
      setRecoveryRegistry(reg);
      if (reg.actions?.length && !propActionKey) setPropActionKey(reg.actions[0].action_key);
      setApprovals(appList);
      setReports(repList);
      setApiCollections(cols);
      setApiHistory(hist);
    } catch {
      // Handled per action
    }
  }

  useEffect(() => {
    Promise.all([
      apiRequest("/api/diagnostics/targets"),
      apiRequest("/api/ai/status").catch(() => null),
    ])
      .then(([t, st]) => {
        setTargets(t);
        if (t.private_lab_targets?.length) setServiceKey(t.private_lab_targets[0].service_key);
        setAiStatus(st);
      })
      .catch((err) => setError(err.message));
    loadExtras();
  }, []);

  const catalogModels =
    provider === "openrouter"
      ? aiStatus?.catalog?.openrouter || []
      : provider === "gemini"
        ? aiStatus?.catalog?.gemini || []
        : [];

  async function handleRequestOwnership(targetUrl) {
    setError("");
    setNotice("");
    try {
      const ch = await apiRequest("/api/diagnostics/ownership/challenge", {
        method: "POST",
        body: JSON.stringify({ url: (targetUrl || url).trim() }),
      });
      setOwnershipChallenge(ch);
    } catch (err) {
      setError(err.message || "Failed to generate ownership challenge.");
    }
  }

  async function handleVerifyOwnership(targetUrl) {
    setError("");
    setNotice("");
    try {
      const res = await apiRequest("/api/diagnostics/ownership/verify", {
        method: "POST",
        body: JSON.stringify({ url: (targetUrl || url).trim(), method: ownershipMethod }),
      });
      setTier("authorized");
      setOwnershipChallenge(null);
      setNotice(`Domain ownership verified for ${res.host} (tier: authorized).`);
    } catch (err) {
      setError(err.message || "Ownership verification failed.");
    }
  }

  async function handleRun(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    setResult(null);
    const id = `run-${Date.now().toString(36)}`;
    setRunId(id);
    setRunning(true);
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const res = await apiRequest("/api/diagnostics/investigate", {
        method: "POST",
        signal: controller.signal,
        body: JSON.stringify({
          target_mode: targetMode,
          url: targetMode === "public" ? url.trim() : null,
          service_key: targetMode === "private_lab" ? serviceKey : null,
          goal: goal.trim(),
          provider,
          model: model || null,
          run_id: id,
          tier,
        }),
      });
      setResult(res);
      await loadExtras();
    } catch (err) {
      if (err.name === "AbortError") setNotice("Investigation cancelled.");
      else setError(err.message || "Diagnostic investigation failed.");
    } finally {
      abortRef.current = null;
      setRunning(false);
    }
  }

  async function handleCancel() {
    if (runId) {
      apiRequest(`/api/diagnostics/investigate/${runId}/cancel`, { method: "POST" }).catch(() => {});
    }
    abortRef.current?.abort();
    setRunning(false);
  }

  async function handleCreateIncidentDraft() {
    if (!result?.incident_draft) return;
    setError("");
    setNotice("");
    try {
      const created = await apiRequest("/api/incidents", {
        method: "POST",
        body: JSON.stringify({
          title: result.incident_draft.title,
          description: result.incident_draft.description,
          category: result.incident_draft.category,
          subcategory: "Diagnostics",
          impact: result.incident_draft.impact,
          urgency: result.incident_draft.urgency,
          severity: result.incident_draft.impact === "Medium" ? "Major" : "Minor",
        }),
      });
      setNotice(`Created incident ${created.ticket_number} from diagnostic evidence.`);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleApiStudio(e) {
    e.preventDefault();
    setError("");
    setApiResult(null);
    try {
      const res = await apiRequest("/api/diagnostics/api-studio", {
        method: "POST",
        body: JSON.stringify({
          url: apiUrl.trim(),
          method: apiMethod,
          expected_status: Number(apiExpectedStatus),
          expected_keys: apiExpectedKeys.split(",").map((k) => k.trim()).filter(Boolean),
        }),
      });
      setApiResult(res);
      await loadExtras();
    } catch (err) {
      setError(err.message);
    }
  }

  function explainStatusCode(code) {
    if (!code) return "No HTTP response received.";
    if (code >= 200 && code < 300) return "2xx Success — endpoint responded normally.";
    if (code >= 300 && code < 400) return "3xx Redirect — resource moved or redirected.";
    if (code === 401 || code === 403) return `${code} Access Denied — authentication or WAF/policy restriction.`;
    if (code === 404) return "404 Not Found — endpoint path does not exist.";
    if (code === 429) return "429 Rate Limited — upstream quota or throttling active.";
    if (code >= 500) return `${code} Server Error — upstream application or dependency failure.`;
    return `HTTP ${code}`;
  }

  async function handleSaveCollection() {
    if (!apiColName.trim()) return;
    setError("");
    try {
      await apiRequest("/api/diagnostics/api-studio/collections", {
        method: "POST",
        body: JSON.stringify({
          name: apiColName.trim(),
          url: apiUrl.trim(),
          method: apiMethod,
          expected_status: Number(apiExpectedStatus),
          expected_keys: apiExpectedKeys.split(",").map((k) => k.trim()).filter(Boolean),
        }),
      });
      setApiColName("");
      setNotice("Saved API endpoint to collection.");
      await loadExtras();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCreateApiIncident() {
    if (!apiResult) return;
    setError("");
    try {
      const inc = await apiRequest("/api/incidents", {
        method: "POST",
        body: JSON.stringify({
          title: `API Check Failed: ${apiResult.host || apiUrl}`,
          description: `${apiResult.evidence || "API check failed"}\nStatus: ${apiResult.status_code}\nMissing keys: ${(apiResult.missing_keys || []).join(", ") || "None"}`,
          category: "Software & Applications",
          subcategory: "API",
          impact: "Medium",
          urgency: "High",
          severity: "Major",
        }),
      });
      setNotice(`Created incident ${inc.ticket_number} from API Studio failure.`);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleBrowserCheck(e) {
    e.preventDefault();
    setError("");
    setBrowserResult(null);
    try {
      const res = await apiRequest("/api/diagnostics/browser-check", {
        method: "POST",
        body: JSON.stringify({ url: browserUrl.trim() }),
      });
      setBrowserResult(res);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleProposeRecovery(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    const spec = (recoveryRegistry.actions || []).find((a) => a.action_key === propActionKey);
    if (!spec) return;
    try {
      await apiRequest("/api/diagnostics/approvals", {
        method: "POST",
        body: JSON.stringify({
          action_key: spec.action_key,
          service_key: spec.service_key,
          reason: propReason,
          evidence_summary: result?.evidence?.join("; ") || "Manual recovery proposal",
        }),
      });
      setNotice(`Proposed ${spec.action_key} (Pending human approval).`);
      await loadExtras();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleApprovalDecision(id, action) {
    setError("");
    setNotice("");
    try {
      const res = await apiRequest(`/api/diagnostics/approvals/${id}/${action}`, { method: "POST" });
      setNotice(`Approval #${res.id}: ${res.status}${res.after_status ? ` (Retest: ${res.after_status})` : ""}`);
      await loadExtras();
    } catch (err) {
      setError(err.message);
    }
  }

  const dnsObs = result?.observations?.find((o) => o.check === "dns_lookup");
  const httpObs = result?.observations?.find((o) => o.check === "http_probe");
  const tlsObs = result?.observations?.find((o) => o.check === "tls_inspect");
  const labObs = result?.observations?.find((o) => o.check === "private_lab_probe");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {DIAG_TABS.map((t) => (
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

      <div className="alert-info" style={{ marginBottom: 0, display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
        <div>
          <span className="badge badge-resolved" style={{ marginRight: 8 }}>Tier: {tier}</span>
          <strong>Public-Only Policy:</strong> Basic checks (DNS, HTTP, TLS) run read-only on public websites; API Studio &amp; Browser Check need{" "}
          <span className="mono">authorized</span> tier (domain-ownership proof or admin).{" "}
          <em>Results show how the server reaches the site, not your local browser connection.</em>
        </div>
        <button type="button" className="btn btn-secondary" onClick={() => setShowOwnership((v) => !v)}>
          {showOwnership ? "Hide Ownership Check" : "Verify Domain Ownership"}
        </button>
      </div>

      {showOwnership && (
        <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
            <strong>Domain-Ownership Verification (Unlocks <span className="mono">authorized</span> tier)</strong>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <select className="input" style={{ width: "auto" }} aria-label="Ownership verification method" value={ownershipMethod} onChange={(e) => setOwnershipMethod(e.target.value)}>
                <option value="well_known">/.well-known/resolvanta-verify.txt</option>
                <option value="dns_txt">DNS TXT (_resolvanta-verify)</option>
              </select>
              <button type="button" className="btn btn-secondary" onClick={() => handleRequestOwnership(tab === "api_studio" ? apiUrl : tab === "browser" ? browserUrl : url)}>
                Generate Token
              </button>
              <button type="button" className="btn btn-primary" disabled={!ownershipChallenge} onClick={() => handleVerifyOwnership(tab === "api_studio" ? apiUrl : tab === "browser" ? browserUrl : url)}>
                Verify Ownership
              </button>
            </div>
          </div>
          {ownershipChallenge && (
            <div className="mono" style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
              Host: {ownershipChallenge.host} | Token ({ownershipChallenge.expires_in_seconds}s TTL): <strong>{ownershipChallenge.token}</strong>
              <br />
              {ownershipMethod === "dns_txt"
                ? `Add TXT record ${ownershipChallenge.dns_txt_record} = "${ownershipChallenge.dns_txt_value}"`
                : `Host token at ${ownershipChallenge.well_known_url}`}
            </div>
          )}
        </div>
      )}

      {error && <div className="alert-error">{error}</div>}
      {notice && (
        <div className="alert-info" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
          <span>{notice}</span>
          {onOpenIncidents && notice.includes("INC-") && (
            <button type="button" className="btn btn-secondary" onClick={onOpenIncidents}>
              View Incidents
            </button>
          )}
        </div>
      )}

      {tab === "investigate" && (
        <>
          <form className="card" onSubmit={handleRun}>
            <h3 style={{ marginTop: 0 }}>Run Diagnostic Investigation</h3>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => setTargetMode("public")}
              >
                Public Website Check
              </button>
            </div>

            <div className="form-grid">
              {targetMode === "public" ? (
                <div className="field">
                  <label htmlFor="diagnostics-url">Authorized Website URL</label>
                  <input id="diagnostics-url" className="input" required value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com" />
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 6 }}>
                    {(targets.public_examples || []).map((ex) => (
                      <button key={ex} type="button" className="btn btn-secondary" style={{ padding: "3px 8px", fontSize: "0.75rem" }} onClick={() => setUrl(ex)}>
                        {ex}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="field">
                  <label htmlFor="diagnostics-serviceKey">Disposable Private Lab Target</label>
                  <select id="diagnostics-serviceKey" className="select" value={serviceKey} onChange={(e) => setServiceKey(e.target.value)}>
                    {(targets.private_lab_targets || []).map((t) => (
                      <option key={t.service_key} value={t.service_key}>{t.name} ({t.service_key})</option>
                    ))}
                  </select>
                </div>
              )}

              <div className="field">
                <label htmlFor="diagnostics-provider">Investigation Engine / AI Provider</label>
                <select id="diagnostics-provider" className="select" value={provider} onChange={(e) => { setProvider(e.target.value); setModel(""); }}>
                  <option value="rule_based">Rule-Based (Deterministic Offline)</option>
                  <option value="auto" disabled={!aiStatus?.external_enabled}>Auto (Agentic AI -&gt; Rule-Based)</option>
                  <option value="openrouter" disabled={!aiStatus?.providers_configured?.openrouter || !aiStatus?.external_enabled}>OpenRouter (Free Tier Tool Calling)</option>
                  <option value="gemini" disabled={!aiStatus?.providers_configured?.gemini || !aiStatus?.external_enabled}>Gemini (Free Tier Function Calling)</option>
                </select>
              </div>

              {catalogModels.length > 0 && (
                <div className="field">
                  <label htmlFor="diagnostics-model">Free-Tier Model</label>
                  <select id="diagnostics-model" className="select" value={model} onChange={(e) => setModel(e.target.value)}>
                    <option value="">Provider Default</option>
                    {catalogModels.map((m) => <option key={m.id} value={m.id}>{m.label} ({m.id})</option>)}
                  </select>
                </div>
              )}

              <div className="field">
                <label htmlFor="diagnostics-goal">Investigation Goal</label>
                <input id="diagnostics-goal" className="input" required minLength={4} value={goal} onChange={(e) => setGoal(e.target.value)} />
              </div>
            </div>

            <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
              <button type="submit" className="btn btn-primary" disabled={running}>
                {running ? "Running Live Checks..." : "Start Investigation"}
              </button>
              {running && (
                <button type="button" className="btn btn-secondary" onClick={handleCancel}>Cancel</button>
              )}
            </div>
          </form>

          {result && (
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              <div className="card" style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
                <div>
                  <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                    <span className="badge badge-resolved">{result.investigation_mode}</span>
                    <span className="badge badge-closed">{result.target_mode === "public" ? "Live Public Check" : "Simulated Private Lab"}</span>
                    {result.model && <span className="mono" style={{ fontSize: "0.78rem" }}>{result.provider}: {result.model}</span>}
                    {result.fallback_reason && <span className="mono" style={{ fontSize: "0.78rem", color: "#f6c177" }}>Fallback: {result.fallback_reason}</span>}
                  </div>
                  <div className="mono" style={{ fontSize: "0.78rem", color: "var(--text-secondary)", marginTop: 4 }}>
                    Run ID: {result.run_id} | Target: {result.target} | Total Duration: {result.duration_ms}ms
                  </div>
                </div>
                <button type="button" className="btn btn-primary" onClick={handleCreateIncidentDraft}>Create Incident Draft</button>
              </div>

              <div className="kpi-grid" style={{ marginBottom: 0 }}>
                {dnsObs && (
                  <div className="kpi-card">
                    <div className="kpi-label">DNS Resolution ({dnsObs.mode})</div>
                    <div className="kpi-value" style={{ fontSize: "1.2rem" }}>{dnsObs.status.toUpperCase()}</div>
                    <div className="mono" style={{ fontSize: "0.74rem", color: "var(--text-secondary)", marginTop: 4 }}>
                      {(dnsObs.resolved_ips || []).join(", ") || dnsObs.evidence} ({dnsObs.latency_ms}ms)
                    </div>
                  </div>
                )}
                {httpObs && (
                  <div className="kpi-card">
                    <div className="kpi-label">HTTP Probe ({httpObs.mode})</div>
                    <div className="kpi-value" style={{ fontSize: "1.2rem" }}>
                      {httpObs.status === "reachable_bot_protected"
                        ? "Reachable (Bot-Protected)"
                        : httpObs.status_code
                          ? `HTTP ${httpObs.status_code}`
                          : httpObs.category}
                    </div>
                    <div className="mono" style={{ fontSize: "0.74rem", color: "var(--text-secondary)", marginTop: 4 }}>
                      {httpObs.category} | {httpObs.latency_ms}ms | Redirects: {(httpObs.redirects || []).length}
                    </div>
                  </div>
                )}
                {tlsObs && (
                  <div className="kpi-card">
                    <div className="kpi-label">TLS Certificate ({tlsObs.mode})</div>
                    <div className="kpi-value" style={{ fontSize: "1.2rem" }}>{tlsObs.days_remaining != null ? `${tlsObs.days_remaining}d left` : tlsObs.status.toUpperCase()}</div>
                    <div className="mono" style={{ fontSize: "0.74rem", color: "var(--text-secondary)", marginTop: 4 }}>{tlsObs.tls_version || tlsObs.evidence}</div>
                  </div>
                )}
                {labObs && (
                  <div className="kpi-card">
                    <div className="kpi-label">Private Lab Probe ({labObs.mode})</div>
                    <div className="kpi-value" style={{ fontSize: "1.2rem" }}>{labObs.status_code ? `HTTP ${labObs.status_code}` : "UNREACHABLE"}</div>
                    <div className="mono" style={{ fontSize: "0.74rem", color: "var(--text-secondary)", marginTop: 4 }}>{labObs.latency_ms}ms | {labObs.service_key}</div>
                  </div>
                )}
              </div>

              <div className="form-grid">
                <div className="card">
                  <h3 style={{ marginTop: 0 }}>Tool Activity Timeline</h3>
                  <div className="table-wrap" tabIndex={0}>
                    <table>
                      <thead><tr><th>Step</th><th>Tool</th><th>Status</th><th>Observed Evidence</th></tr></thead>
                      <tbody>
                        {(result.timeline || []).map((t, idx) => (
                          <tr key={idx}>
                            <td className="mono">{t.step}</td>
                            <td className="mono">{t.tool}</td>
                            <td>{t.status}</td>
                            <td style={{ fontSize: "0.84rem" }}>{t.summary}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
                <div className="card">
                  <h3 style={{ marginTop: 0 }}>Probable Root Causes & Next Steps</h3>
                  {result.ai_summary && <div className="alert-info" style={{ fontSize: "0.84rem" }}><strong>Agent Summary:</strong> {result.ai_summary}</div>}
                  <ul style={{ paddingLeft: 18, marginTop: 0 }}>
                    {(result.probable_causes || []).map((c, idx) => (
                      <li key={idx} style={{ marginBottom: 6 }}>
                        <strong>[{c.confidence}] {c.cause}</strong>
                        <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>{c.evidence}</div>
                      </li>
                    ))}
                  </ul>
                  <h4 style={{ marginBottom: 6 }}>Recommended Troubleshooting Steps</h4>
                  <ol style={{ paddingLeft: 18, margin: 0, fontSize: "0.86rem" }}>
                    {(result.recommended_steps || []).map((st, idx) => <li key={idx}>{st}</li>)}
                  </ol>
                </div>
              </div>
            </div>
          )}
        </>
      )}

      {tab === "api_studio" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>API Testing Studio (Read-Only GET/HEAD, Tier 2 Authorized)</h3>
            {apiCollections.length > 0 && (
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 10 }}>
                {apiCollections.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    className="btn btn-secondary"
                    style={{ padding: "4px 10px", fontSize: "0.78rem" }}
                    onClick={() => {
                      setApiUrl(c.url);
                      setApiMethod(c.method);
                      setApiExpectedStatus(c.expected_status);
                      setApiExpectedKeys((c.expected_keys || []).join(","));
                    }}
                  >
                    {c.name} ({c.method})
                  </button>
                ))}
              </div>
            )}
            <form onSubmit={handleApiStudio}>
              <div className="form-grid">
                <div className="field"><label htmlFor="diagnostics-apiUrl">Authorized Endpoint URL</label><input id="diagnostics-apiUrl" className="input" required value={apiUrl} onChange={(e) => setApiUrl(e.target.value)} /></div>
                <div className="field"><label htmlFor="diagnostics-apiMethod">Method</label><select id="diagnostics-apiMethod" className="select" value={apiMethod} onChange={(e) => setApiMethod(e.target.value)}><option value="GET">GET</option><option value="HEAD">HEAD</option></select></div>
                <div className="field"><label htmlFor="diagnostics-apiExpectedStatus">Expected HTTP Status</label><input id="diagnostics-apiExpectedStatus" className="input" type="number" value={apiExpectedStatus} onChange={(e) => setApiExpectedStatus(e.target.value)} /></div>
                <div className="field"><label htmlFor="diagnostics-apiExpectedKeys">Expected JSON Keys (comma-separated)</label><input id="diagnostics-apiExpectedKeys" className="input" value={apiExpectedKeys} onChange={(e) => setApiExpectedKeys(e.target.value)} /></div>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10, alignItems: "center" }}>
                <button type="submit" className="btn btn-primary">Run Read-Only API Check</button>
                <input className="input" style={{ width: 200 }} placeholder="Collection name..." value={apiColName} onChange={(e) => setApiColName(e.target.value)} />
                <button type="button" className="btn btn-secondary" onClick={handleSaveCollection}>Save to Collection</button>
              </div>
            </form>
            {apiResult && (
              <div style={{ marginTop: 12 }}>
                <div className="terminal-box">
                  {`Status: ${apiResult.status.toUpperCase()} (HTTP ${apiResult.status_code})\nExplanation: ${explainStatusCode(apiResult.status_code)}\nLatency: ${apiResult.latency_ms}ms\nContent-Type: ${apiResult.content_type}\nJSON Valid: ${apiResult.json_valid}\nSchema Keys: ${(apiResult.schema_keys || []).join(", ") || "N/A"}\nMissing Keys: ${(apiResult.missing_keys || []).join(", ") || "None"}`}
                </div>
                {apiResult.status !== "pass" && (
                  <button type="button" className="btn btn-secondary" style={{ marginTop: 8 }} onClick={handleCreateApiIncident}>
                    Create Incident from Failed API Check
                  </button>
                )}
              </div>
            )}
          </div>
          {apiHistory.length > 0 && (
            <div className="card">
              <h3 style={{ marginTop: 0 }}>API Request History &amp; Before/After Comparison</h3>
              {apiHistory.length >= 2 && (
                <div className="alert-info" style={{ fontSize: "0.82rem" }}>
                  <strong>Latest vs Previous ({apiHistory[0].url}):</strong>{" "}
                  HTTP {apiHistory[1].status_code ?? "err"} ({apiHistory[1].latency_ms}ms) &rarr;{" "}
                  HTTP {apiHistory[0].status_code ?? "err"} ({apiHistory[0].latency_ms}ms) |{" "}
                  Delta: {apiHistory[0].latency_ms - apiHistory[1].latency_ms}ms
                </div>
              )}
              <div className="table-wrap" tabIndex={0}>
                <table>
                  <thead><tr><th>URL</th><th>Method</th><th>Status</th><th>Latency</th><th>Outcome</th></tr></thead>
                  <tbody>
                    {apiHistory.slice(0, 10).map((h) => (
                      <tr key={h.id}>
                        <td className="mono">{h.url}</td>
                        <td className="mono">{h.method}</td>
                        <td className="mono">{h.status_code ?? "—"}</td>
                        <td className="mono">{h.latency_ms}ms</td>
                        <td>{h.passed ? "pass" : "fail"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "browser" && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Browser & Same-Origin Asset Check</h3>
          <form onSubmit={handleBrowserCheck} style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "flex-end" }}>
            <div className="field" style={{ flex: 1, minWidth: 260, marginBottom: 0 }}>
              <label htmlFor="diagnostics-browserUrl">Authorized Website URL</label>
              <input id="diagnostics-browserUrl" className="input" required value={browserUrl} onChange={(e) => setBrowserUrl(e.target.value)} />
            </div>
            <button type="submit" className="btn btn-primary">Inspect Page & Links</button>
          </form>
          {browserResult && (
            <div style={{ marginTop: 12 }}>
              <div className="alert-info">
                <strong>Headless Browser Status:</strong> {browserResult.playwright_available ? "Available" : "Unavailable (Playwright not installed) — safe HTTP & same-origin link check executed."}
              </div>
              <div className="terminal-box">
                {`Evidence: ${browserResult.evidence}\nPage Load: ${browserResult.page_load_ms}ms\nAsset/Link Refs Found: ${browserResult.resource_references_found}\nBroken Same-Origin Links: ${(browserResult.broken_links || []).length}`}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "approvals" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <form className="card" onSubmit={handleProposeRecovery}>
            <h3 style={{ marginTop: 0 }}>Propose Private Lab Self-Healing Action</h3>
            <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>
              Follows <strong>Detect → Diagnose → Recommend → Approve → Recover → Retest → Verify</strong>. Actions expire in 5 minutes and cannot be replayed.
            </p>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="diagnostics-propActionKey">Allowlisted Recovery Action</label>
                <select id="diagnostics-propActionKey" className="select" value={propActionKey} onChange={(e) => setPropActionKey(e.target.value)}>
                  {(recoveryRegistry.actions || []).map((a) => (
                    <option key={a.action_key} value={a.action_key}>{a.label}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="diagnostics-propReason">Justification / Diagnostic Reason</label>
                <input id="diagnostics-propReason" className="input" required minLength={5} value={propReason} onChange={(e) => setPropReason(e.target.value)} />
              </div>
            </div>
            <button type="submit" className="btn btn-primary" disabled={!recoveryRegistry.enabled}>Propose Recovery (Requires Approval)</button>
          </form>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Human Approval Queue</h3>
            <div className="table-wrap" tabIndex={0}>
              <table>
                <thead><tr><th>ID</th><th>Action / Target</th><th>Risk & Rollback</th><th>Before → After</th><th>Status</th><th>Decision</th></tr></thead>
                <tbody>
                  {approvals.map((a) => (
                    <tr key={a.id}>
                      <td className="mono">#{a.id}</td>
                      <td>
                        <div><strong>{a.action_key}</strong> ({a.target_service_key})</div>
                        <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>{a.reason}</div>
                      </td>
                      <td style={{ fontSize: "0.78rem" }}>
                        <div><strong>{a.risk_level}</strong></div>
                        <div>{a.rollback_instructions}</div>
                      </td>
                      <td className="mono" style={{ fontSize: "0.78rem" }}>{a.before_status || "—"} → {a.after_status || "Pending"}</td>
                      <td>{a.status}</td>
                      <td>
                        {a.status === "Pending" && (
                          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                            <button type="button" className="btn btn-primary" style={{ padding: "4px 8px", fontSize: "0.75rem" }} onClick={() => handleApprovalDecision(a.id, "approve")}>Approve & Execute</button>
                            <button type="button" className="btn btn-secondary" style={{ padding: "4px 8px", fontSize: "0.75rem" }} onClick={() => handleApprovalDecision(a.id, "reject")}>Reject</button>
                            <button type="button" className="btn btn-secondary" style={{ padding: "4px 8px", fontSize: "0.75rem" }} onClick={() => handleApprovalDecision(a.id, "cancel")}>Cancel</button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {tab === "reports" && (
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
            <h3 style={{ margin: 0 }}>Investigation Reports</h3>
            <div style={{ display: "flex", gap: 8 }}>
              <a href="/api/diagnostics/reports/export.csv" className="btn btn-secondary" download="resolvanta_investigation_reports.csv">Export CSV</a>
              <button type="button" className="btn btn-primary" onClick={() => window.print()}>Print Report</button>
            </div>
          </div>
          <div className="table-wrap" tabIndex={0} style={{ marginTop: 12 }}>
            <table>
              <thead><tr><th>Run ID</th><th>Target</th><th>Engine / Provider</th><th>Status</th><th>Duration</th><th>Inspect</th></tr></thead>
              <tbody>
                {reports.map((r) => (
                  <tr key={r.run_id}>
                    <td className="mono">{r.run_id}</td>
                    <td className="mono">{r.target}</td>
                    <td>{r.investigation_mode} ({r.provider}{r.model_name ? `: ${r.model_name}` : ""})</td>
                    <td>{r.status}</td>
                    <td className="mono">{r.duration_ms}ms</td>
                    <td>
                      <button type="button" className="btn btn-secondary" style={{ padding: "4px 8px", fontSize: "0.75rem" }} onClick={() => setSelectedReport(r)}>
                        View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {selectedReport && (
            <div className="terminal-box" style={{ marginTop: 12 }}>
              {`Investigation Report: ${selectedReport.run_id}\nTarget: ${selectedReport.target} (${selectedReport.target_mode})\nEngine: ${selectedReport.investigation_mode} | Provider: ${selectedReport.provider}\nEvidence:\n- ${(selectedReport.report?.evidence || []).join("\n- ")}\nLimitations: Non-blocking read-only diagnostics; OCSP stapling offline.`}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
