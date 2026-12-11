"use client";
import React from "react";
import { Sparkles, X } from "lucide-react";

function Section({ title, items }) {
  if (!items || items.length === 0) return null;
  return (
    <div style={{ marginBottom: 14 }}>
      <h4 style={{ margin: "0 0 6px", fontSize: "0.9rem", color: "var(--slate-navy)" }}>{title}</h4>
      <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.86rem", color: "var(--text-secondary)" }}>
        {items.map((item, i) => (
          <li key={i} style={{ marginBottom: 4 }}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

export default function WhatsNewModal({ release, onDismiss, onExplore }) {
  if (!release) return null;

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="whats-new-title">
      <div className="modal-card">
        <div className="toolbar" style={{ marginBottom: 10 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Sparkles size={18} color="#35C5B1" />
            <span className="badge badge-resolved mono">v{release.version}</span>
            <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>{release.date}</span>
          </div>
          <button type="button" className="btn" style={{ padding: "4px 8px" }} onClick={onDismiss} aria-label="Close">
            <X size={16} />
          </button>
        </div>

        <h2 id="whats-new-title" style={{ margin: "0 0 14px", fontSize: "1.2rem" }}>
          What&apos;s New: {release.title}
        </h2>

        <Section title="New Features" items={release.new_features} />
        <Section title="Improvements" items={release.improvements} />
        <Section title="Bug Fixes" items={release.bug_fixes} />
        <Section title="Security Updates" items={release.security_updates} />

        <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 18 }}>
          <button type="button" className="btn" onClick={onDismiss}>
            Dismiss
          </button>
          <button type="button" className="btn btn-teal" onClick={onExplore}>
            Explore Update
          </button>
        </div>
      </div>
    </div>
  );
}
