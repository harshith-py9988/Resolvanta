"use client";
import React, { useEffect, useMemo, useState } from "react";
import { flexRender, getCoreRowModel, getSortedRowModel, useReactTable } from "@tanstack/react-table";
import { apiRequest } from "../api";
import StatusBadge from "../components/StatusBadge";
import { Badge } from "../components/ui/badge";
import { TICKET_QUEUES, TICKET_TYPES, computeMatrixPriority, ticketCreateSchema } from "../lib/schemas";

const CATEGORIES = [
  "Network Connectivity",
  "Email & Collaboration",
  "Access & Permissions",
  "Hardware & Peripherals",
  "Software & Applications",
  "VPN & Remote Access",
  "Identity & Access",
  "Endpoint Performance",
  "System Administration",
];

export default function IncidentsPage({ user }) {
  const [incidents, setIncidents] = useState([]);
  const [selected, setSelected] = useState(null);
  const [engineers, setEngineers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [queueFilter, setQueueFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [sorting, setSorting] = useState([]);
  const [showCreate, setShowCreate] = useState(false);

  const [newForm, setNewForm] = useState({
    title: "",
    description: "",
    category: "Network Connectivity",
    subcategory: "DNS",
    ticket_type: "Incident",
    queue_name: "General L1",
    impact: "High",
    urgency: "Medium",
    severity: "Major",
    asset_id: "",
  });
  const [assets, setAssets] = useState([]);
  const [problems, setProblems] = useState([]);
  const [linkProblemId, setLinkProblemId] = useState("");
  const [majorUpdate, setMajorUpdate] = useState("");
  const [pirForm, setPirForm] = useState({
    summary: "",
    business_impact: "",
    root_cause: "",
    resolution: "",
    lessons_learned: "",
    preventive_actions: "",
  });
  const [pirKbDraft, setPirKbDraft] = useState(null);
  const [warRoom, setWarRoom] = useState(null);

  const [commentText, setCommentText] = useState("");
  const [internalNote, setInternalNote] = useState(false);
  const [workNotes, setWorkNotes] = useState("");
  const [rootCause, setRootCause] = useState("");
  const [resolution, setResolution] = useState("");
  const [verification, setVerification] = useState("");
  const [reopenReason, setReopenReason] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [escLevel, setEscLevel] = useState("L2");
  const [escReason, setEscReason] = useState("");
  const [kbDraft, setKbDraft] = useState(null);
  const [triageSuggestion, setTriageSuggestion] = useState(null);
  const [qualityReview, setQualityReview] = useState(null);
  const [logInput, setLogInput] = useState("");
  const [logAnalysis, setLogAnalysis] = useState(null);
  const [replayData, setReplayData] = useState(null);

  const isGuest = user.mode === "guest";
  const isStaff = isGuest || user.role === "Support Engineer" || user.role === "Administrator";

  async function loadList() {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (search) params.set("search", search);
      if (statusFilter) params.set("status", statusFilter);
      if (priorityFilter) params.set("priority", priorityFilter);
      if (queueFilter) params.set("queue_name", queueFilter);
      if (typeFilter) params.set("ticket_type", typeFilter);
      const data = await apiRequest(`/api/incidents?${params.toString()}`);
      setIncidents(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function openDetail(id) {
    setError("");
    try {
      const detail = await apiRequest(`/api/incidents/${id}`);
      setSelected(detail);
      setWorkNotes(detail.troubleshooting_notes || "");
      setRootCause(detail.root_cause || "");
      setResolution(detail.resolution_summary || "");
      setVerification(detail.verification_notes || "");
      setAssigneeId(detail.assignee_id ? String(detail.assignee_id) : String(user.id));
      setLinkProblemId(detail.problem_id ? String(detail.problem_id) : "");
      apiRequest(`/api/enterprise/pir/${id}`)
        .then((res) => {
          if (res.pir) {
            setPirForm({
              summary: res.pir.summary || "",
              business_impact: res.pir.business_impact || "",
              root_cause: res.pir.root_cause || "",
              resolution: res.pir.resolution || "",
              lessons_learned: res.pir.lessons_learned || "",
              preventive_actions: res.pir.preventive_actions || "",
            });
            setPirKbDraft(res.kb_draft || null);
          } else {
            setPirKbDraft(null);
          }
        })
        .catch(() => {});
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadList();
  }, [statusFilter, priorityFilter, queueFilter, typeFilter]);

  useEffect(() => {
    if (isStaff && !isGuest) {
      apiRequest("/api/admin/engineers").then(setEngineers).catch(() => {});
    }
    apiRequest("/api/enterprise/assets").then(setAssets).catch(() => {});
    apiRequest("/api/enterprise/problems").then(setProblems).catch(() => {});
  }, [isStaff, isGuest]);

  async function handleCreate(e) {
    e.preventDefault();
    setError("");
    const parsed = ticketCreateSchema.safeParse(newForm);
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message || "Please check ticket details.");
      return;
    }
    try {
      const created = await apiRequest("/api/incidents", {
        method: "POST",
        body: JSON.stringify({
          ...parsed.data,
          asset_id: newForm.asset_id ? Number(newForm.asset_id) : null,
        }),
      });
      setShowCreate(false);
      setNewForm({
        title: "",
        description: "",
        category: "Network Connectivity",
        subcategory: "DNS",
        ticket_type: "Incident",
        queue_name: "General L1",
        impact: "High",
        urgency: "Medium",
        severity: "Major",
        asset_id: "",
      });
      await loadList();
      await openDetail(created.id);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleAssign() {
    if (!selected) return;
    const targetId = isGuest ? 0 : Number(assigneeId);
    if (!isGuest && !targetId) return;
    setError("");
    try {
      const updated = await apiRequest(`/api/incidents/${selected.id}/assign`, {
        method: "POST",
        body: JSON.stringify({ assignee_id: targetId }),
      });
      setSelected(updated);
      await loadList();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleTransition(nextStatus) {
    if (!selected) return;
    setError("");
    try {
      const payload =
        user.role === "Employee"
          ? { status: nextStatus, verification_notes: verification }
          : {
              status: nextStatus,
              troubleshooting_notes: workNotes,
              root_cause: rootCause,
              resolution_summary: resolution,
              verification_notes: verification,
            };
      const updated = await apiRequest(`/api/incidents/${selected.id}/status`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setSelected(updated);
      await loadList();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleReopen(e) {
    e.preventDefault();
    if (!selected || !reopenReason.trim()) return;
    if (!window.confirm("Are you sure you want to reopen this incident?")) return;
    setError("");
    try {
      const updated = await apiRequest(`/api/incidents/${selected.id}/reopen`, {
        method: "POST",
        body: JSON.stringify({ reason: reopenReason }),
      });
      setReopenReason("");
      setSelected(updated);
      await loadList();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleAddComment(e) {
    e.preventDefault();
    if (!selected || !commentText.trim()) return;
    setError("");
    try {
      await apiRequest(`/api/incidents/${selected.id}/comments`, {
        method: "POST",
        body: JSON.stringify({ body: commentText, is_internal: internalNote }),
      });
      setCommentText("");
      await openDetail(selected.id);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleEscalate(e) {
    e.preventDefault();
    if (!selected || !escReason.trim()) return;
    setError("");
    try {
      const updated = await apiRequest(`/api/incidents/${selected.id}/escalate`, {
        method: "POST",
        body: JSON.stringify({ escalation_level: escLevel, reason: escReason }),
      });
      setEscReason("");
      setSelected(updated);
      await loadList();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRate(rating) {
    if (!selected) return;
    setError("");
    try {
      const updated = await apiRequest(`/api/incidents/${selected.id}/rating`, {
        method: "POST",
        body: JSON.stringify({ rating }),
      });
      setSelected(updated);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDraftKb() {
    if (!selected) return;
    setError("");
    try {
      const draft = await apiRequest(`/api/kb/draft-from-incident/${selected.id}`, {
        method: "POST",
      });
      setKbDraft(draft);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleTriageSuggest() {
    if (!newForm.title.trim() || !newForm.description.trim()) return;
    setError("");
    try {
      const res = await apiRequest("/api/intelligence/triage-suggest", {
        method: "POST",
        body: JSON.stringify({ title: newForm.title, description: newForm.description }),
      });
      setTriageSuggestion(res);
    } catch (err) {
      setError(err.message);
    }
  }

  function applyTriageSuggestion() {
    if (!triageSuggestion) return;
    setNewForm((prev) => ({
      ...prev,
      category: triageSuggestion.suggested_category,
      subcategory: triageSuggestion.suggested_subcategory,
      impact: triageSuggestion.suggested_impact,
      urgency: triageSuggestion.suggested_urgency,
    }));
  }

  async function handleQualityReview() {
    setError("");
    try {
      const res = await apiRequest("/api/intelligence/resolution-review", {
        method: "POST",
        body: JSON.stringify({
          troubleshooting_notes: workNotes,
          root_cause: rootCause,
          resolution_summary: resolution,
          verification_notes: verification,
        }),
      });
      setQualityReview(res);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleAnalyzeLog(e) {
    e.preventDefault();
    if (!logInput.trim()) return;
    setError("");
    try {
      const res = await apiRequest("/api/intelligence/analyze-log", {
        method: "POST",
        body: JSON.stringify({ log_text: logInput }),
      });
      setLogAnalysis(res);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleLoadReplay() {
    if (!selected) return;
    setError("");
    try {
      const res = await apiRequest(`/api/intelligence/incident/${selected.id}/replay`);
      setReplayData(res);
    } catch (err) {
      setError(err.message);
    }
  }

  const columns = useMemo(
    () => [
      {
        accessorKey: "ticket_number",
        header: "Ticket ID",
        cell: ({ row }) => (
          <button type="button" className="ticket-link" onClick={(event) => {
            event.stopPropagation();
            openDetail(row.original.id);
          }}>
            {row.original.ticket_number}
          </button>
        ),
      },
      {
        accessorKey: "ticket_type",
        header: "Type",
        meta: { className: "hide-md" },
        cell: ({ row }) => (
          <Badge tone={row.original.ticket_type === "Service Request" ? "info" : "default"}>
            {row.original.ticket_type === "Service Request" ? "Request" : "Incident"}
          </Badge>
        ),
      },
      {
        accessorKey: "queue_name",
        header: "Queue",
        meta: { className: "hide-md" },
        cell: ({ row }) => <span style={{ fontSize: "0.78rem" }}>{row.original.queue_name || "General L1"}</span>,
      },
      {
        accessorKey: "title",
        header: "Title",
        cell: ({ row }) => (
          <span>
            {row.original.title}
            {row.original.is_overdue && (
              <span style={{ color: "var(--danger)", fontSize: "0.75rem", marginLeft: 6 }}>(Overdue)</span>
            )}
          </span>
        ),
      },
      {
        accessorKey: "priority",
        header: "Priority",
        cell: ({ row }) => <StatusBadge value={row.original.priority} />,
      },
      {
        accessorKey: "escalation_level",
        header: "Tier",
        meta: { className: "hide-md" },
        cell: ({ row }) => <span className="mono">{row.original.escalation_level || "L1"}</span>,
      },
      {
        accessorKey: "status",
        header: "Status",
        cell: ({ row }) => <StatusBadge value={row.original.status} />,
      },
      {
        accessorKey: "created_at",
        header: "Created",
        meta: { className: "hide-md" },
        cell: ({ row }) => new Date(row.original.created_at).toLocaleDateString(),
      },
    ],
    []
  );

  const table = useReactTable({
    data: incidents,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  if (selected) {
    return (
      <div>
        <div className="toolbar">
          <button type="button" className="btn" onClick={() => setSelected(null)}>
            ← Back to Incidents
          </button>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <StatusBadge value={selected.priority} />
            <StatusBadge value={selected.status} />
          </div>
        </div>

        {error && <div className="alert-error">{error}</div>}

        <div className="split-grid">
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div className="card">
              <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                {selected.ticket_number} • {selected.category} / {selected.subcategory}
              </div>
              <h2 style={{ margin: "6px 0 10px" }}>{selected.title}</h2>
              <p style={{ margin: 0, whiteSpace: "pre-wrap" }}>{selected.description}</p>
            </div>

            {isStaff && (
              <div className="card">
                <h3 style={{ marginTop: 0 }}>Investigation & Resolution</h3>
                <div className="field">
                  <label htmlFor="incidents-workNotes">Troubleshooting Notes</label>
                  <textarea id="incidents-workNotes"
                    className="textarea"
                    value={workNotes}
                    onChange={(e) => setWorkNotes(e.target.value)}
                    placeholder="Record diagnostic commands run and findings..."
                  />
                </div>
                <div className="field">
                  <label htmlFor="incidents-rootCause">Root Cause Analysis</label>
                  <textarea id="incidents-rootCause"
                    className="textarea"
                    value={rootCause}
                    onChange={(e) => setRootCause(e.target.value)}
                    placeholder="Document verified root cause..."
                  />
                </div>
                <div className="field">
                  <label htmlFor="incidents-resolution">Resolution Summary</label>
                  <textarea id="incidents-resolution"
                    className="textarea"
                    value={resolution}
                    onChange={(e) => setResolution(e.target.value)}
                    placeholder="Document steps taken to resolve the issue..."
                  />
                </div>

                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {(selected.status === "Assigned" || selected.status === "Waiting for user") && (
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => handleTransition("In Progress")}
                    >
                      {selected.status === "Waiting for user" ? "Resume Investigation (In Progress)" : "Start Investigation (In Progress)"}
                    </button>
                  )}
                  {(selected.status === "Assigned" || selected.status === "In Progress") && (
                    <button
                      type="button"
                      className="btn"
                      onClick={() => handleTransition("Waiting for user")}
                    >
                      Pause SLA (Waiting for user)
                    </button>
                  )}
                  {(selected.status === "In Progress" || selected.status === "Waiting for user") && (
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => handleTransition("Resolved")}
                    >
                      Submit Resolution (Resolved)
                    </button>
                  )}
                  {selected.status === "Resolved" && user.role === "Administrator" && (
                    <button
                      type="button"
                      className="btn"
                      onClick={() => handleTransition("Closed")}
                    >
                      Close Incident
                    </button>
                  )}
                  <button type="button" className="btn" onClick={handleQualityReview}>
                    AI Resolution Quality Review
                  </button>
                </div>
                {qualityReview && (
                  <div className="alert-info" style={{ marginTop: 12, marginBottom: 0 }}>
                    <strong>Resolution Quality Score: {qualityReview.quality_score}/100</strong>{" "}
                    ({qualityReview.ready_for_closure ? "Ready for closure" : "Needs more detail"})
                    {qualityReview.suggestions.length > 0 && (
                      <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                        {qualityReview.suggestions.map((s, i) => <li key={i}>{s}</li>)}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            )}

            <div className="card">
              <h3 style={{ marginTop: 0 }}>AI Log Analyzer (Untrusted Input Redacted)</h3>
              <form onSubmit={handleAnalyzeLog}>
                <div className="field">
                  <textarea
                    className="textarea"
                    value={logInput}
                    onChange={(e) => setLogInput(e.target.value)}
                    placeholder="Paste fictional or sanitized error log (HTTP 500, DNS NXDOMAIN, SQL OperationalError, Service 1069)..."
                    minLength={5}
                    required
                  />
                </div>
                <button type="submit" className="btn">Analyze Log</button>
              </form>
              {logAnalysis && (
                <div className="terminal-box" style={{ marginTop: 10 }}>
                  {`Type: ${logAnalysis.error_type}\nLikely Causes: ${logAnalysis.likely_causes.join("; ")}\nDiagnostic Steps: ${logAnalysis.diagnostic_steps.join(" -> ")}\nSolutions: ${logAnalysis.possible_solutions.join("; ")}`}
                </div>
              )}
            </div>

            {(selected.status === "Resolved" || selected.status === "Closed") && (
              <div className="card">
                <h3 style={{ marginTop: 0 }}>Satisfaction Rating &amp; Knowledge Draft</h3>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
                  <span style={{ fontSize: "0.86rem", fontWeight: 600 }}>Rate Resolution (1–5):</span>
                  {[1, 2, 3, 4, 5].map((num) => (
                    <button
                      key={num}
                      type="button"
                      className={`btn ${selected.satisfaction_rating === num ? "btn-primary" : ""}`}
                      style={{ padding: "5px 10px" }}
                      onClick={() => handleRate(num)}
                    >
                      {num} ★
                    </button>
                  ))}
                  {selected.satisfaction_rating && (
                    <span className="badge badge-resolved">Rated {selected.satisfaction_rating}/5</span>
                  )}
                </div>
                <button type="button" className="btn" onClick={handleDraftKb}>
                  Draft Knowledge Base Article
                </button>
                {kbDraft && (
                  <div className="terminal-box" style={{ marginTop: 10 }}>
                    {`${kbDraft.title}\nCategory: ${kbDraft.category}\nSummary: ${kbDraft.summary}\nResolution: ${kbDraft.resolution_steps}`}
                  </div>
                )}
              </div>
            )}

            {selected.status === "Resolved" && (
              <div className="card">
                <h3 style={{ marginTop: 0 }}>Verify Resolution</h3>
                <div className="field">
                  <label htmlFor="incidents-verification">Verification Notes</label>
                  <textarea id="incidents-verification"
                    className="textarea"
                    value={verification}
                    onChange={(e) => setVerification(e.target.value)}
                    placeholder="Confirm whether the issue is resolved..."
                  />
                </div>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => handleTransition("Closed")}
                >
                  Verify & Close Incident
                </button>
              </div>
            )}

            {(selected.status === "Resolved" || selected.status === "Closed") && (
              <div className="card">
                <h3 style={{ marginTop: 0 }}>Post-Incident Review (PIR) & Sanitized KB Draft</h3>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    setError("");
                    try {
                      const res = await apiRequest(`/api/enterprise/pir/${selected.id}`, {
                        method: "POST",
                        body: JSON.stringify(pirForm),
                      });
                      setPirKbDraft(res.kb_draft);
                    } catch (err) {
                      setError(err.message);
                    }
                  }}
                >
                  <div className="form-grid">
                    <div className="field"><label htmlFor="incidents-pirForm-summary">Summary</label><input id="incidents-pirForm-summary" className="input" required minLength={5} value={pirForm.summary} onChange={(e) => setPirForm({ ...pirForm, summary: e.target.value })} /></div>
                    <div className="field"><label htmlFor="incidents-pirForm-business_impact">Business Impact</label><input id="incidents-pirForm-business_impact" className="input" required minLength={5} value={pirForm.business_impact} onChange={(e) => setPirForm({ ...pirForm, business_impact: e.target.value })} /></div>
                    <div className="field"><label htmlFor="incidents-pirForm-root_cause">Root Cause</label><input id="incidents-pirForm-root_cause" className="input" required minLength={5} value={pirForm.root_cause} onChange={(e) => setPirForm({ ...pirForm, root_cause: e.target.value })} /></div>
                    <div className="field"><label htmlFor="incidents-pirForm-resolution">Resolution</label><input id="incidents-pirForm-resolution" className="input" required minLength={5} value={pirForm.resolution} onChange={(e) => setPirForm({ ...pirForm, resolution: e.target.value })} /></div>
                    <div className="field"><label htmlFor="incidents-pirForm-lessons_learned">Lessons Learned</label><input id="incidents-pirForm-lessons_learned" className="input" required minLength={5} value={pirForm.lessons_learned} onChange={(e) => setPirForm({ ...pirForm, lessons_learned: e.target.value })} /></div>
                    <div className="field"><label htmlFor="incidents-pirForm-preventive_actions">Preventive Actions</label><input id="incidents-pirForm-preventive_actions" className="input" required minLength={5} value={pirForm.preventive_actions} onChange={(e) => setPirForm({ ...pirForm, preventive_actions: e.target.value })} /></div>
                  </div>
                  <button type="submit" className="btn btn-primary" style={{ marginTop: 8 }}>Save PIR & Generate Sanitized KB Draft</button>
                </form>
                {pirKbDraft && (
                  <div className="terminal-box" style={{ marginTop: 10 }}>
                    {`[Sanitized KB Draft]\nTitle: ${pirKbDraft.title}\nSummary: ${pirKbDraft.summary}\nRoot Cause: ${pirKbDraft.root_cause}\nResolution: ${pirKbDraft.resolution_steps}\nPreventive: ${pirKbDraft.preventive_actions}`}
                  </div>
                )}
              </div>
            )}

            {(selected.status === "Resolved" || selected.status === "Closed") && (
              <div className="card">
                <h3 style={{ marginTop: 0 }}>Reopen Incident</h3>
                <form onSubmit={handleReopen}>
                  <div className="field">
                    <label htmlFor="incidents-reopenReason">Reason for Reopening</label>
                    <input id="incidents-reopenReason"
                      className="input"
                      required
                      minLength={5}
                      value={reopenReason}
                      onChange={(e) => setReopenReason(e.target.value)}
                      placeholder="Explain why the issue needs further investigation..."
                    />
                  </div>
                  <button type="submit" className="btn btn-danger">
                    Reopen Incident
                  </button>
                </form>
              </div>
            )}

            <div className="card">
              <h3 style={{ marginTop: 0 }}>Comments ({selected.comments.length})</h3>
              <div style={{ display: "flex", flexDirection: "column", gap: 10, marginBottom: 14 }}>
                {selected.comments.map((c) => (
                  <div
                    key={c.id}
                    style={{
                      padding: 10,
                      borderRadius: 6,
                      background: c.is_internal ? "#fffbeb" : "#f8fafc",
                      border: "1px solid var(--border-color)",
                    }}
                  >
                    <div style={{ fontSize: "0.8rem", color: "var(--text-muted)", marginBottom: 4 }}>
                      <strong>{c.author_name}</strong> ({c.author_role}) •{" "}
                      {new Date(c.created_at).toLocaleString()}
                      {c.is_internal ? " • Internal Note" : ""}
                    </div>
                    <div style={{ whiteSpace: "pre-wrap" }}>{c.body}</div>
                  </div>
                ))}
              </div>
              <form onSubmit={handleAddComment}>
                <div className="field">
                  <textarea
                    className="textarea"
                    required
                    value={commentText}
                    onChange={(e) => setCommentText(e.target.value)}
                    placeholder="Add a comment or update..."
                  />
                </div>
                {isStaff && (
                  <label style={{ display: "flex", gap: 6, alignItems: "center", fontSize: "0.85rem", marginBottom: 10 }}>
                    <input
                      type="checkbox"
                      checked={internalNote}
                      onChange={(e) => setInternalNote(e.target.checked)}
                    />
                    Internal IT note (hidden from employee)
                  </label>
                )}
                <button type="submit" className="btn btn-primary">
                  Post Comment
                </button>
              </form>
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div className="card">
              <h3 style={{ marginTop: 0 }}>Ticket Details</h3>
              <div style={{ fontSize: "0.875rem", display: "grid", gap: 8 }}>
                <div><strong>Reporter:</strong> {selected.reporter_name}</div>
                <div><strong>Assignee:</strong> {selected.assignee_name || "Unassigned"}</div>
                <div><strong>Severity:</strong> {selected.severity} {selected.is_major_incident && <span className="badge badge-critical">MAJOR INCIDENT</span>}</div>
                <div>
                  <button
                    type="button"
                    className="btn btn-primary"
                    style={{ marginTop: 4 }}
                    onClick={async () => {
                      if (warRoom && warRoom.incident?.id === selected.id) {
                        setWarRoom(null);
                        return;
                      }
                      const wr = await apiRequest(`/api/operations/war-room/${selected.id}`).catch(() => null);
                      setWarRoom(wr);
                    }}
                  >
                    {warRoom && warRoom.incident?.id === selected.id ? "Close War Room" : "Open Incident War Room"}
                  </button>
                </div>
                {warRoom && warRoom.incident?.id === selected.id && (
                  <div className="card" style={{ padding: 10, border: "1px solid var(--accent)", background: "rgba(15,23,42,0.5)" }}>
                    <strong>Incident War Room — {warRoom.incident.ticket_number}</strong>
                    <div style={{ fontSize: "0.78rem", marginTop: 6, display: "grid", gap: 4 }}>
                      <div><strong>Diagnostic Runs:</strong> {(warRoom.diagnostic_evidence || []).length}</div>
                      <div><strong>Related Problems:</strong> {(warRoom.related_problems || []).map((p) => p.problem_number).join(", ") || "None"}</div>
                      <div><strong>Recovery Approvals:</strong> {(warRoom.recovery_approvals || []).map((a) => `${a.action_key} (${a.status})`).join(", ") || "None"}</div>
                      <div><strong>Timeline Events:</strong> {(warRoom.timeline || []).length}</div>
                      {warRoom.affected_dependencies && (
                        <div><strong>Upstream Impacted:</strong> {(warRoom.affected_dependencies.upstream_impacted || []).map((u) => u.asset_tag).join(", ") || "None"}</div>
                      )}
                      <div><strong>PIR:</strong> {warRoom.post_incident_review ? warRoom.post_incident_review.summary : "Pending"}</div>
                    </div>
                  </div>
                )}
                <div><strong>Reopened:</strong> {selected.reopened_count} time(s)</div>
                <div>
                  <strong>SLA Due:</strong>{" "}
                  {selected.due_at ? new Date(selected.due_at).toLocaleString() : "N/A"}
                  {selected.is_overdue && (
                    <span style={{ color: "var(--danger)", fontWeight: 600 }}> (Overdue)</span>
                  )}
                </div>
                <div style={{ marginTop: 6, paddingTop: 8, borderTop: "1px solid var(--border-color)" }}>
                  <label style={{ fontSize: "0.78rem", display: "block", marginBottom: 4 }}>Link Problem Record</label>
                  <div style={{ display: "flex", gap: 6 }}>
                    <select className="select" value={linkProblemId} onChange={(e) => setLinkProblemId(e.target.value)}>
                      <option value="">Select problem...</option>
                      {problems.map((p) => (
                        <option key={p.id} value={p.id}>{p.problem_number} — {p.title}</option>
                      ))}
                    </select>
                    <button
                      type="button"
                      className="btn"
                      onClick={async () => {
                        if (!linkProblemId) return;
                        setError("");
                        try {
                          await apiRequest(`/api/enterprise/problems/${linkProblemId}/link-incident/${selected.id}`, { method: "POST" });
                          await openDetail(selected.id);
                        } catch (err) {
                          setError(err.message);
                        }
                      }}
                    >
                      Link
                    </button>
                  </div>
                </div>
                <div style={{ marginTop: 6, paddingTop: 8, borderTop: "1px solid var(--border-color)" }}>
                  <label style={{ fontSize: "0.78rem", display: "block", marginBottom: 4 }}>Major Incident & Simulated Stakeholder Update</label>
                  <div style={{ display: "flex", gap: 6 }}>
                    <input
                      className="input"
                      placeholder="Simulated stakeholder update..."
                      value={majorUpdate}
                      onChange={(e) => setMajorUpdate(e.target.value)}
                    />
                    <button
                      type="button"
                      className="btn"
                      onClick={async () => {
                        if (!majorUpdate.trim()) return;
                        setError("");
                        try {
                          const upd = await apiRequest(`/api/incidents/${selected.id}/major`, {
                            method: "POST",
                            body: JSON.stringify({ is_major_incident: true, stakeholder_update: majorUpdate }),
                          });
                          setMajorUpdate("");
                          setSelected(upd);
                        } catch (err) {
                          setError(err.message);
                        }
                      }}
                    >
                      Declare Major
                    </button>
                  </div>
                </div>
              </div>

              {isStaff && (
                <div style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid var(--border-color)" }}>
                  {!isGuest && (
                    <div className="field">
                      <label htmlFor="incidents-assigneeId">Assign Engineer</label>
                      <select id="incidents-assigneeId"
                        className="select"
                        value={assigneeId}
                        onChange={(e) => setAssigneeId(e.target.value)}
                        disabled={user.role === "Support Engineer"}
                      >
                        {engineers.map((eng) => (
                          <option key={eng.id} value={eng.id}>
                            {eng.full_name} ({eng.role})
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                  <button type="button" className="btn" onClick={handleAssign}>
                    {isGuest || user.role === "Support Engineer" ? "Assign to Me" : "Assign Engineer"}
                  </button>

                  <form onSubmit={handleEscalate} style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid var(--border-color)" }}>
                    <div style={{ fontSize: "0.82rem", fontWeight: 600, marginBottom: 6 }}>
                      Escalation Tier (Current: {selected.escalation_level})
                    </div>
                    <div className="field">
                      <select className="select" value={escLevel} onChange={(e) => setEscLevel(e.target.value)}>
                        <option value="L1">L1 — Service Desk</option>
                        <option value="L2">L2 — Specialist Support</option>
                        <option value="L3">L3 — Engineering / Systems</option>
                      </select>
                    </div>
                    <div className="field">
                      <input
                        className="input"
                        required
                        minLength={3}
                        value={escReason}
                        onChange={(e) => setEscReason(e.target.value)}
                        placeholder="Escalation reason..."
                      />
                    </div>
                    <button type="submit" className="btn">Escalate Ticket</button>
                  </form>
                </div>
              )}
            </div>

            <div className="card">
              <div className="toolbar" style={{ marginBottom: 10 }}>
                <h3 style={{ margin: 0 }}>Status History &amp; Replay</h3>
                <button type="button" className="btn" style={{ padding: "4px 10px", fontSize: "0.78rem" }} onClick={handleLoadReplay}>
                  Load Replay
                </button>
              </div>
              {replayData && (
                <div className="alert-info" style={{ fontSize: "0.8rem" }}>
                  Chronological Replay ({replayData.events.length} recorded events)
                </div>
              )}
              <div style={{ display: "flex", flexDirection: "column", gap: 10, fontSize: "0.84rem" }}>
                {selected.history.map((h) => (
                  <div key={h.id} style={{ borderLeft: "2px solid var(--accent)", paddingLeft: 10 }}>
                    <div><strong>{h.action}</strong> → {h.to_status}</div>
                    <div style={{ color: "var(--text-secondary)" }}>{h.note}</div>
                    <div style={{ color: "var(--text-muted)", fontSize: "0.75rem" }}>
                      {h.actor_name} • {new Date(h.created_at).toLocaleString()}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div>
      {error && <div className="alert-error">{error}</div>}

      <div className="toolbar">
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", flex: 1 }}>
          <input
            className="input"
            style={{ maxWidth: 260 }}
            placeholder="Search ticket ID or title..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadList()}
          />
          <select
            className="select"
            style={{ maxWidth: 160 }}
            aria-label="Status filter"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">All Statuses</option>
            <option value="Open">Open</option>
            <option value="Assigned">Assigned</option>
            <option value="In Progress">In Progress</option>
            <option value="Waiting for user">Waiting for user</option>
            <option value="Resolved">Resolved</option>
            <option value="Closed">Closed</option>
          </select>
          <select
            className="select"
            style={{ maxWidth: 150 }}
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            aria-label="Ticket type filter"
          >
            <option value="">All Types</option>
            {TICKET_TYPES.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
          <select
            className="select"
            style={{ maxWidth: 150 }}
            aria-label="Priority filter"
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
          >
            <option value="">All Priorities</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>
          <button type="button" className="btn" onClick={loadList}>
            Search
          </button>
        </div>

        <button
          type="button"
          className="btn btn-primary"
          onClick={() => setShowCreate((v) => !v)}
        >
          {showCreate ? "Cancel" : "+ New Ticket"}
        </button>
      </div>

      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 14 }} role="group" aria-label="Technician Queues">
        <button
          type="button"
          className={`btn ${queueFilter === "" ? "btn-primary" : "btn-secondary"}`}
          style={{ padding: "5px 11px", fontSize: "0.78rem" }}
          aria-pressed={queueFilter === ""}
          onClick={() => setQueueFilter("")}
        >
          All Queues
        </button>
        {TICKET_QUEUES.map((q) => (
          <button
            key={q}
            type="button"
            className={`btn ${queueFilter === q ? "btn-primary" : "btn-secondary"}`}
            style={{ padding: "5px 11px", fontSize: "0.78rem" }}
            aria-pressed={queueFilter === q}
            onClick={() => setQueueFilter(q)}
          >
            {q}
          </button>
        ))}
      </div>

      {showCreate && (
        <form className="card" style={{ marginBottom: 18 }} onSubmit={handleCreate}>
          <h3 style={{ marginTop: 0 }}>Create Support Incident</h3>
          <div className="field">
            <label htmlFor="incidents-newForm-title">Title</label>
            <input id="incidents-newForm-title"
              className="input"
              required
              minLength={5}
              value={newForm.title}
              onChange={(e) => setNewForm({ ...newForm, title: e.target.value })}
              placeholder="e.g., Unable to access websites despite being connected to Wi-Fi"
            />
          </div>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="incidents-newForm-ticket_type">Ticket Type</label>
              <select id="incidents-newForm-ticket_type"
                className="select"
                value={newForm.ticket_type}
                onChange={(e) => setNewForm({ ...newForm, ticket_type: e.target.value })}
              >
                {TICKET_TYPES.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="incidents-newForm-queue_name">Technician Queue</label>
              <select id="incidents-newForm-queue_name"
                className="select"
                value={newForm.queue_name}
                onChange={(e) => setNewForm({ ...newForm, queue_name: e.target.value })}
              >
                {TICKET_QUEUES.map((q) => (
                  <option key={q} value={q}>{q}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="incidents-newForm-category">Category</label>
              <select id="incidents-newForm-category"
                className="select"
                value={newForm.category}
                onChange={(e) => setNewForm({ ...newForm, category: e.target.value })}
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="incidents-newForm-subcategory">Subcategory</label>
              <input id="incidents-newForm-subcategory"
                className="input"
                value={newForm.subcategory}
                onChange={(e) => setNewForm({ ...newForm, subcategory: e.target.value })}
              />
            </div>
            <div className="field">
              <label htmlFor="incidents-newForm-impact">Impact</label>
              <select id="incidents-newForm-impact"
                className="select"
                value={newForm.impact}
                onChange={(e) => setNewForm({ ...newForm, impact: e.target.value })}
              >
                <option value="Low">Low (Single User)</option>
                <option value="Medium">Medium (Department)</option>
                <option value="High">High (Organization-wide)</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="incidents-newForm-urgency">Urgency</label>
              <select id="incidents-newForm-urgency"
                className="select"
                value={newForm.urgency}
                onChange={(e) => setNewForm({ ...newForm, urgency: e.target.value })}
              >
                <option value="Low">Low (Workaround Exists)</option>
                <option value="Medium">Medium (Degraded)</option>
                <option value="High">High (Blocked)</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="incidents-newForm-severity">Severity</label>
              <select id="incidents-newForm-severity"
                className="select"
                value={newForm.severity}
                onChange={(e) => setNewForm({ ...newForm, severity: e.target.value })}
              >
                <option value="Minor">Minor</option>
                <option value="Moderate">Moderate</option>
                <option value="Major">Major</option>
                <option value="Critical">Critical</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="incidents-newForm-asset_id">Fictional Asset (Optional)</label>
              <select id="incidents-newForm-asset_id"
                className="select"
                value={newForm.asset_id}
                onChange={(e) => setNewForm({ ...newForm, asset_id: e.target.value })}
              >
                <option value="">None</option>
                {assets.map((a) => (
                  <option key={a.id} value={a.id}>{a.asset_tag} — {a.name}</option>
                ))}
              </select>
            </div>
          </div>
          <div className="field">
            <label htmlFor="incidents-newForm-description">Description & Symptoms</label>
            <textarea id="incidents-newForm-description"
              className="textarea"
              required
              minLength={10}
              value={newForm.description}
              onChange={(e) => setNewForm({ ...newForm, description: e.target.value })}
              placeholder="Describe what happened, error messages, and when it started..."
            />
          </div>
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", marginBottom: 10 }}>
            <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
              Calculated SLA Priority:
            </span>
            <StatusBadge value={computeMatrixPriority(newForm.impact, newForm.urgency)} />
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button type="submit" className="btn btn-primary">
              Submit Ticket
            </button>
            <button type="button" className="btn" onClick={handleTriageSuggest}>
              AI Triage Suggest
            </button>
          </div>

          {triageSuggestion && (
            <div className="alert-info" style={{ marginTop: 12, marginBottom: 0 }}>
              <div>
                <strong>Suggested:</strong> {triageSuggestion.suggested_category} /{" "}
                {triageSuggestion.suggested_subcategory} • Impact: {triageSuggestion.suggested_impact}, Urgency:{" "}
                {triageSuggestion.suggested_urgency} → <strong>{triageSuggestion.suggested_priority}</strong>
              </div>
              <ul style={{ margin: "6px 0", paddingLeft: 18 }}>
                {triageSuggestion.reasons.map((r, i) => <li key={i}>{r}</li>)}
              </ul>
              <button type="button" className="btn btn-teal" onClick={applyTriageSuggestion}>
                Apply Suggestion
              </button>
            </div>
          )}
        </form>
      )}

      <div className="card">
        {loading ? (
          <div>Loading incidents...</div>
        ) : incidents.length === 0 ? (
          <div style={{ color: "var(--text-muted)" }}>No incidents match your filters.</div>
        ) : (
          <div className="table-wrap" tabIndex={0}>
            <table>
              <thead>
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id}>
                    {hg.headers.map((header) => (
                      <th
                        key={header.id}
                        className={header.column.columnDef.meta?.className || ""}
                        aria-sort={{ asc: "ascending", desc: "descending" }[header.column.getIsSorted()]}
                      >
                        <button type="button" className="sort-heading" onClick={header.column.getToggleSortingHandler()}>
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          <span aria-hidden="true">{{ asc: " ▲", desc: " ▼" }[header.column.getIsSorted()] ?? ""}</span>
                        </button>
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((row) => (
                  <tr
                    key={row.id}
                    className="clickable"
                    onClick={() => openDetail(row.original.id)}
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className={cell.column.columnDef.meta?.className || ""}>
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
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
