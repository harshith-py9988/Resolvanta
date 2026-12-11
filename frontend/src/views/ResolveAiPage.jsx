"use client";
import React, { useEffect, useState } from "react";
import { apiRequest } from "../api";

const QUICK_PROMPTS = [
  "User connected to Wi-Fi but cannot open websites (DNS)",
  "Workstation has 169.254.x.x APIPA IP address",
  "VPN hangs at connecting from hotel Wi-Fi",
  "Windows service failed with exit code 1069",
];

export default function ResolveAiPage() {
  const [statusInfo, setStatusInfo] = useState(null);
  const [message, setMessage] = useState("");
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest("/api/ai/status")
      .then(setStatusInfo)
      .catch((err) => setError(err.message));
  }, []);

  async function sendQuery(textToSend) {
    const q = (textToSend ?? message).trim();
    if (!q) return;
    setError("");
    setLoading(true);
    try {
      const res = await apiRequest("/api/ai/chat", {
        method: "POST",
        body: JSON.stringify({ message: q }),
      });
      setHistory((prev) => [...prev, { question: q, ...res }]);
      if (!textToSend) setMessage("");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="alert-info">
        <strong>Resolve AI Mode:</strong>{" "}
        {statusInfo?.external_enabled
          ? "External AI Provider Active"
          : "Local Knowledge Base & Lab Fallback (External AI Disabled Until Approved)"}{" "}
        — Never executes OS commands and never shares credentials or other users&apos; incidents.
      </div>

      {error && <div className="alert-error">{error}</div>}

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Ask Resolve AI</h3>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
          {QUICK_PROMPTS.map((p) => (
            <button
              key={p}
              type="button"
              className="btn"
              style={{ fontSize: "0.78rem", padding: "5px 10px" }}
              onClick={() => sendQuery(p)}
              disabled={loading}
            >
              {p}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendQuery();
          }}
          style={{ display: "flex", gap: 10 }}
        >
          <input
            className="input"
            placeholder="Describe a technical issue (e.g., DNS timeout, DHCP failure, service error)..."
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            minLength={2}
            maxLength={1000}
            required
          />
          <button type="submit" className="btn btn-teal" disabled={loading}>
            {loading ? "Analyzing..." : "Ask AI"}
          </button>
        </form>
      </div>

      {history.length === 0 ? (
        <div className="card" style={{ color: "var(--text-muted)" }}>
          Ask a troubleshooting question above or select a quick prompt to get Knowledge Base and
          support guidance.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {[...history].reverse().map((item, idx) => (
            <div key={idx} className="card">
              <div style={{ fontWeight: 600, marginBottom: 8 }}>Q: {item.question}</div>
              <div className="terminal-box" style={{ marginBottom: 10 }}>
                {item.reply}
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <span className="badge badge-assigned mono">{item.mode}</span>
                {item.references.map((ref, rIdx) => (
                  <span key={rIdx} className="badge badge-closed">
                    {ref.type}: {ref.title}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
