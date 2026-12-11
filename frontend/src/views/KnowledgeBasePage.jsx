"use client";
import React, { useEffect, useState } from "react";
import { apiRequest } from "../api";

export default function KnowledgeBasePage({ user }) {
  const [articles, setArticles] = useState([]);
  const [search, setSearch] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    title: "",
    category: "Network Connectivity",
    summary: "",
    symptoms: "",
    diagnostic_steps: "",
    windows_commands: "",
    linux_commands: "",
    networking_commands: "",
    resolution_steps: "",
    verification_steps: "",
  });

  const canManage = user?.role === "Administrator" || user?.role === "Support Engineer";

  async function loadArticles() {
    try {
      const q = search ? `?search=${encodeURIComponent(search)}` : "";
      const data = await apiRequest(`/api/kb${q}`);
      setArticles(data);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadArticles();
  }, []);

  async function handleCreate(e) {
    e.preventDefault();
    setError("");
    try {
      await apiRequest("/api/kb", {
        method: "POST",
        body: JSON.stringify(form),
      });
      setShowCreate(false);
      await loadArticles();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      {error && <div className="alert-error">{error}</div>}
      <div className="toolbar">
        <div style={{ display: "flex", gap: 8, flex: 1 }}>
          <input
            className="input"
            style={{ maxWidth: 340 }}
            placeholder="Search KB articles or commands (e.g., ipconfig, DNS, systemctl)..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadArticles()}
          />
          <button type="button" className="btn" onClick={loadArticles}>
            Search
          </button>
        </div>
        {canManage && (
          <button type="button" className="btn btn-primary" onClick={() => setShowCreate((v) => !v)}>
            {showCreate ? "Cancel" : "+ New KB Article"}
          </button>
        )}
      </div>

      {showCreate && (
        <form className="card" style={{ marginBottom: 16 }} onSubmit={handleCreate}>
          <h3 style={{ marginTop: 0 }}>Publish Knowledge Base Article</h3>
          <div className="form-grid">
            <div className="field">
              <label>Title</label>
              <input className="input" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            </div>
            <div className="field">
              <label>Category</label>
              <input className="input" required value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
            </div>
          </div>
          <div className="field">
            <label>Summary</label>
            <textarea className="textarea" required value={form.summary} onChange={(e) => setForm({ ...form, summary: e.target.value })} />
          </div>
          <div className="form-grid">
            <div className="field">
              <label>Symptoms</label>
              <textarea className="textarea" required value={form.symptoms} onChange={(e) => setForm({ ...form, symptoms: e.target.value })} />
            </div>
            <div className="field">
              <label>Diagnostic Steps</label>
              <textarea className="textarea" required value={form.diagnostic_steps} onChange={(e) => setForm({ ...form, diagnostic_steps: e.target.value })} />
            </div>
          </div>
          <div className="form-grid">
            <div className="field">
              <label>Windows Commands</label>
              <textarea className="textarea" value={form.windows_commands} onChange={(e) => setForm({ ...form, windows_commands: e.target.value })} />
            </div>
            <div className="field">
              <label>Linux Commands</label>
              <textarea className="textarea" value={form.linux_commands} onChange={(e) => setForm({ ...form, linux_commands: e.target.value })} />
            </div>
            <div className="field">
              <label>Networking Commands</label>
              <textarea className="textarea" value={form.networking_commands} onChange={(e) => setForm({ ...form, networking_commands: e.target.value })} />
            </div>
          </div>
          <div className="form-grid">
            <div className="field">
              <label>Resolution Steps</label>
              <textarea className="textarea" required value={form.resolution_steps} onChange={(e) => setForm({ ...form, resolution_steps: e.target.value })} />
            </div>
            <div className="field">
              <label>Verification Steps</label>
              <textarea className="textarea" required value={form.verification_steps} onChange={(e) => setForm({ ...form, verification_steps: e.target.value })} />
            </div>
          </div>
          <button type="submit" className="btn btn-primary">Publish Article</button>
        </form>
      )}

      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        {articles.map((art) => (
          <div key={art.id} className="card">
            <div style={{ fontSize: "0.78rem", color: "var(--accent)", fontWeight: 600 }}>
              {art.category}
            </div>
            <h3 style={{ margin: "4px 0 8px" }}>{art.title}</h3>
            <p style={{ margin: "0 0 12px", color: "var(--text-secondary)" }}>{art.summary}</p>
            <div className="form-grid">
              <div>
                <strong>Symptoms</strong>
                <p style={{ whiteSpace: "pre-wrap", fontSize: "0.875rem" }}>{art.symptoms}</p>
                <strong>Diagnostic Procedure</strong>
                <p style={{ whiteSpace: "pre-wrap", fontSize: "0.875rem" }}>{art.diagnostic_steps}</p>
              </div>
              <div>
                <strong>Resolution Steps</strong>
                <p style={{ whiteSpace: "pre-wrap", fontSize: "0.875rem" }}>{art.resolution_steps}</p>
                <strong>Verification</strong>
                <p style={{ whiteSpace: "pre-wrap", fontSize: "0.875rem" }}>{art.verification_steps}</p>
              </div>
            </div>
            <div className="form-grid" style={{ marginTop: 10 }}>
              {art.windows_commands && (
                <div>
                  <div style={{ fontSize: "0.78rem", fontWeight: 600, marginBottom: 4 }}>Windows Commands</div>
                  <div className="terminal-box">{art.windows_commands}</div>
                </div>
              )}
              {art.linux_commands && (
                <div>
                  <div style={{ fontSize: "0.78rem", fontWeight: 600, marginBottom: 4 }}>Linux Commands</div>
                  <div className="terminal-box">{art.linux_commands}</div>
                </div>
              )}
              {art.networking_commands && (
                <div>
                  <div style={{ fontSize: "0.78rem", fontWeight: 600, marginBottom: 4 }}>Networking Commands</div>
                  <div className="terminal-box">{art.networking_commands}</div>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
