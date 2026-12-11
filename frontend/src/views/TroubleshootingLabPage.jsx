"use client";
import React, { useEffect, useState } from "react";
import { apiRequest } from "../api";
import StatusBadge from "../components/StatusBadge";

const EVIDENCE_OPTIONS = [
  { id: "ip_valid", label: "Valid IPv4 assigned (not 169.254.x.x)" },
  { id: "apipa_169", label: "169.254.x.x APIPA address" },
  { id: "ping_ok", label: "Ping by IP succeeds (0% loss)" },
  { id: "dns_timeout", label: "nslookup timed out / NXDOMAIN" },
  { id: "dns_ok", label: "DNS hostname resolves" },
  { id: "port_blocked", label: "TCP/UDP port test failed" },
  { id: "service_stopped", label: "Service state STOPPED / failed" },
  { id: "exit_1069", label: "Win32 Exit Code 1069 (logon failure)" },
];

export default function TroubleshootingLabPage() {
  const [tab, setTab] = useState("scenarios");
  const [scenarios, setScenarios] = useState([]);
  const [active, setActive] = useState(null);
  const [loading, setLoading] = useState(true);
  const [runOutputs, setRunOutputs] = useState({});
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");

  // Adaptive Decision Tree state
  const [adaptCategory, setAdaptCategory] = useState("Network Connectivity");
  const [adaptEvidence, setAdaptEvidence] = useState([]);
  const [adaptStep, setAdaptStep] = useState(0);
  const [adaptResult, setAdaptResult] = useState(null);

  // Skill Assessment & Interview Practice state
  const [challenges, setChallenges] = useState([]);
  const [activeChallenge, setActiveChallenge] = useState(null);
  const [selectedCmds, setSelectedCmds] = useState([]);
  const [assessRc, setAssessRc] = useState("");
  const [assessRes, setAssessRes] = useState("");
  const [assessVer, setAssessVer] = useState("");
  const [assessEsc, setAssessEsc] = useState("L1");
  const [hintIdx, setHintIdx] = useState(0);
  const [evalResult, setEvalResult] = useState(null);

  useEffect(() => {
    Promise.all([
      apiRequest("/api/lab/scenarios"),
      apiRequest("/api/assessment/challenges").catch(() => []),
    ])
      .then(([sc, ch]) => {
        setScenarios(sc);
        if (sc.length > 0) setActive(sc[0]);
        setChallenges(ch);
        if (ch.length > 0) setActiveChallenge(ch[0]);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const filtered = scenarios.filter(
    (s) =>
      !search ||
      s.title.toLowerCase().includes(search.toLowerCase()) ||
      s.category.toLowerCase().includes(search.toLowerCase())
  );

  function simulateCommand(cmdObj) {
    setRunOutputs((prev) => ({
      ...prev,
      [active.id]: [
        ...(prev[active.id] || []),
        { command: cmdObj.command, output: cmdObj.simulated_output },
      ],
    }));
  }

  async function runAdaptive(nextStep = 0) {
    setError("");
    try {
      const res = await apiRequest("/api/intelligence/adaptive-troubleshoot", {
        method: "POST",
        body: JSON.stringify({
          category: adaptCategory,
          observed_evidence: adaptEvidence,
          current_step: nextStep,
        }),
      });
      setAdaptStep(res.current_step);
      setAdaptResult(res);
    } catch (err) {
      setError(err.message);
    }
  }

  async function submitAssessment(e) {
    e.preventDefault();
    if (!activeChallenge || selectedCmds.length === 0) return;
    setError("");
    try {
      const res = await apiRequest("/api/assessment/evaluate", {
        method: "POST",
        body: JSON.stringify({
          challenge_id: activeChallenge.id,
          selected_commands: selectedCmds,
          root_cause: assessRc,
          resolution: assessRes,
          verification: assessVer,
          escalation_tier: assessEsc,
        }),
      });
      setEvalResult(res);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <div className="alert-info">
        <strong>Simulated Diagnostics Environment:</strong> All commands and outputs in the
        Troubleshooting Lab are realistic simulations for IT support training. No real operating
        system commands are executed on your computer.
      </div>

      <div className="toolbar" style={{ justifyContent: "flex-start" }}>
        <button
          type="button"
          className={`btn ${tab === "scenarios" ? "btn-primary" : ""}`}
          onClick={() => setTab("scenarios")}
        >
          15 Simulated Scenarios
        </button>
        <button
          type="button"
          className={`btn ${tab === "adaptive" ? "btn-primary" : ""}`}
          onClick={() => setTab("adaptive")}
        >
          Adaptive Decision Tree
        </button>
        <button
          type="button"
          className={`btn ${tab === "assessment" ? "btn-primary" : ""}`}
          onClick={() => setTab("assessment")}
        >
          Skill Assessment &amp; Interview Practice
        </button>
      </div>

      {error && <div className="alert-error">{error}</div>}

      {tab === "scenarios" && (
        <div className="split-grid" style={{ gridTemplateColumns: "1fr 2fr" }}>
          <div className="card">
            <div className="field">
              <input
                className="input"
                placeholder="Filter 15 lab scenarios..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 580, overflowY: "auto" }}>
              {filtered.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  className={`btn ${active?.id === s.id ? "btn-primary" : ""}`}
                  style={{ justifyContent: "flex-start", textAlign: "left" }}
                  onClick={() => setActive(s)}
                >
                  <div>
                    <div style={{ fontWeight: 600 }}>{s.title}</div>
                    <div style={{ fontSize: "0.75rem", opacity: 0.85 }}>
                      {s.category} • {s.difficulty}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="card">
            {loading ? (
              <div>Loading troubleshooting scenarios...</div>
            ) : !active ? (
              <div>Select a scenario to begin.</div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <div className="toolbar" style={{ marginBottom: 0 }}>
                  <h2 style={{ margin: 0, fontSize: "1.15rem" }}>{active.title}</h2>
                  <StatusBadge value={active.expected_final_status} />
                </div>

                <div>
                  <strong>Problem Description:</strong>
                  <p style={{ margin: "4px 0 0" }}>{active.problem_description}</p>
                </div>

                <div>
                  <strong>Reported Symptoms:</strong>
                  <ul style={{ margin: "4px 0 0", paddingLeft: 20 }}>
                    {active.symptoms.map((sym, i) => (
                      <li key={i}>{sym}</li>
                    ))}
                  </ul>
                </div>

                <div>
                  <strong>Interactive Diagnostic Commands (Simulated):</strong>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8 }}>
                    {active.diagnostic_commands.map((cmd, idx) => (
                      <button
                        key={idx}
                        type="button"
                        className="btn"
                        onClick={() => simulateCommand(cmd)}
                      >
                        ▶ Run: <code>{cmd.command}</code>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="terminal-box">
                  {(runOutputs[active.id] || []).length === 0
                    ? "$ Click any diagnostic command above to view its simulated output..."
                    : (runOutputs[active.id] || [])
                        .map((entry) => `$ ${entry.command}\n${entry.output}`)
                        .join("\n\n")}
                </div>

                <div>
                  <strong>Troubleshooting Steps:</strong>
                  <ol style={{ margin: "4px 0 0", paddingLeft: 20 }}>
                    {active.troubleshooting_steps.map((st, i) => (
                      <li key={i}>{st}</li>
                    ))}
                  </ol>
                </div>

                <div className="form-grid">
                  <div className="card" style={{ background: "#f8fafc" }}>
                    <strong>Root Cause</strong>
                    <p style={{ margin: "6px 0 0", fontSize: "0.875rem" }}>{active.root_cause}</p>
                  </div>
                  <div className="card" style={{ background: "#f8fafc" }}>
                    <strong>Recommended Resolution</strong>
                    <p style={{ margin: "6px 0 0", fontSize: "0.875rem" }}>{active.recommended_resolution}</p>
                  </div>
                </div>

                <div>
                  <strong>Verification Procedure:</strong>
                  <p style={{ margin: "4px 0 0", fontSize: "0.875rem" }}>{active.verification_procedure}</p>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "adaptive" && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Adaptive Troubleshooting Engine (Simulated Evidence Tree)</h3>
          <div className="form-grid">
            <div className="field">
              <label>Domain / Category</label>
              <select
                className="select"
                value={adaptCategory}
                onChange={(e) => {
                  setAdaptCategory(e.target.value);
                  setAdaptStep(0);
                  setAdaptResult(null);
                }}
              >
                <option value="Network Connectivity">Network Connectivity</option>
                <option value="VPN & Remote Access">VPN &amp; Remote Access</option>
                <option value="System Administration">System Administration</option>
              </select>
            </div>
            <div className="field">
              <label>Observed Evidence (Select all observed)</label>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {EVIDENCE_OPTIONS.map((ev) => {
                  const checked = adaptEvidence.includes(ev.id);
                  return (
                    <label key={ev.id} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: "0.82rem" }}>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setAdaptEvidence((prev) =>
                            checked ? prev.filter((x) => x !== ev.id) : [...prev, ev.id]
                          )
                        }
                      />
                      {ev.label}
                    </label>
                  );
                })}
              </div>
            </div>
          </div>

          <div style={{ display: "flex", gap: 8 }}>
            <button type="button" className="btn btn-primary" onClick={() => runAdaptive(0)}>
              Get Next Diagnostic Step
            </button>
            {adaptResult && (
              <button type="button" className="btn" onClick={() => runAdaptive(adaptStep)}>
                Advance Step
              </button>
            )}
          </div>

          {adaptResult && (
            <div style={{ marginTop: 16, display: "flex", flexDirection: "column", gap: 10 }}>
              <div className="terminal-box">
                {`[${adaptResult.simulation_notice}]\nStep ${adaptResult.current_step}/${adaptResult.total_steps}: ${adaptResult.next_recommended_command}\nExpected: ${adaptResult.expected_result}`}
              </div>
              <div><strong>Progressive Hint:</strong> {adaptResult.progressive_hint}</div>
              <div>
                <strong>Likely Root Causes:</strong>
                <ul style={{ margin: "4px 0 0", paddingLeft: 20 }}>
                  {adaptResult.likely_root_causes.map((c, i) => <li key={i}>{c}</li>)}
                </ul>
              </div>
              <div>
                <strong>Verification Required Before Closure:</strong>
                <ul style={{ margin: "4px 0 0", paddingLeft: 20 }}>
                  {adaptResult.verification_checklist.map((v, i) => <li key={i}>{v}</li>)}
                </ul>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "assessment" && (
        <div className="split-grid" style={{ gridTemplateColumns: "1fr 2fr" }}>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Interview &amp; Skill Challenges</h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {challenges.map((ch) => (
                <button
                  key={ch.id}
                  type="button"
                  className={`btn ${activeChallenge?.id === ch.id ? "btn-primary" : ""}`}
                  style={{ justifyContent: "flex-start", textAlign: "left" }}
                  onClick={() => {
                    setActiveChallenge(ch);
                    setSelectedCmds([]);
                    setEvalResult(null);
                    setHintIdx(0);
                  }}
                >
                  <div>
                    <div style={{ fontWeight: 600 }}>{ch.title}</div>
                    <div style={{ fontSize: "0.75rem", opacity: 0.85 }}>
                      {ch.difficulty} • {ch.domain}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="card">
            {!activeChallenge ? (
              <div>Select a challenge to start.</div>
            ) : (
              <form onSubmit={submitAssessment}>
                <h2 style={{ marginTop: 0, fontSize: "1.15rem" }}>{activeChallenge.title}</h2>
                <p>{activeChallenge.prompt}</p>

                <div style={{ marginBottom: 12 }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => setHintIdx((i) => Math.min(i + 1, activeChallenge.progressive_hints.length))}
                  >
                    Show Progressive Hint ({hintIdx}/{activeChallenge.progressive_hints.length})
                  </button>
                  {hintIdx > 0 && (
                    <div className="alert-info" style={{ marginTop: 8 }}>
                      {activeChallenge.progressive_hints.slice(0, hintIdx).map((h, i) => (
                        <div key={i}>{h}</div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="field">
                  <label>1. Select Diagnostic Commands (in order)</label>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                    {activeChallenge.available_commands.map((cmd) => {
                      const activeCmd = selectedCmds.includes(cmd);
                      return (
                        <button
                          key={cmd}
                          type="button"
                          className={`btn ${activeCmd ? "btn-primary" : ""}`}
                          onClick={() =>
                            setSelectedCmds((prev) =>
                              activeCmd ? prev.filter((x) => x !== cmd) : [...prev, cmd]
                            )
                          }
                        >
                          <code>{cmd}</code>
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="field">
                  <label>2. Root Cause</label>
                  <input className="input" required minLength={5} value={assessRc} onChange={(e) => setAssessRc(e.target.value)} />
                </div>
                <div className="field">
                  <label>3. Resolution Steps</label>
                  <input className="input" required minLength={5} value={assessRes} onChange={(e) => setAssessRes(e.target.value)} />
                </div>
                <div className="form-grid">
                  <div className="field">
                    <label>4. Verification Check</label>
                    <input className="input" required minLength={5} value={assessVer} onChange={(e) => setAssessVer(e.target.value)} />
                  </div>
                  <div className="field">
                    <label>5. Escalation Tier</label>
                    <select className="select" value={assessEsc} onChange={(e) => setAssessEsc(e.target.value)}>
                      <option value="L1">L1 — Service Desk</option>
                      <option value="L2">L2 — Specialist Support</option>
                      <option value="L3">L3 — Engineering / Systems</option>
                    </select>
                  </div>
                </div>

                <button type="submit" className="btn btn-primary" disabled={selectedCmds.length === 0}>
                  Evaluate Score (0–100)
                </button>

                {evalResult && (
                  <div style={{ marginTop: 16 }} className="card">
                    <div className="toolbar" style={{ marginBottom: 8 }}>
                      <h3 style={{ margin: 0 }}>Deterministic Assessment Score</h3>
                      <span className="badge badge-resolved mono">
                        {evalResult.score} / {evalResult.max_score}
                      </span>
                    </div>
                    <div className="terminal-box" style={{ marginBottom: 10 }}>
                      {Object.entries(evalResult.breakdown)
                        .map(([k, v]) => `${k}: ${v}`)
                        .join("\n")}
                    </div>
                    {evalResult.suggestions.length > 0 && (
                      <ul style={{ margin: "0 0 10px", paddingLeft: 20 }}>
                        {evalResult.suggestions.map((s, i) => <li key={i}>{s}</li>)}
                      </ul>
                    )}
                    <div><strong>Explanation:</strong> {evalResult.post_explanation}</div>
                  </div>
                )}
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
