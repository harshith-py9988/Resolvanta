"use client";
import React from "react";
import releasesData from "../data/releases.json";

function ReleaseSection({ title, items }) {
  if (!items || items.length === 0) return null;
  return (
    <div style={{ marginTop: 12 }}>
      <h4 style={{ margin: "0 0 6px", fontSize: "0.88rem", color: "var(--slate-navy)" }}>{title}</h4>
      <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.86rem", color: "var(--text-secondary)" }}>
        {items.map((item, idx) => (
          <li key={idx} style={{ marginBottom: 4 }}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

export default function ReleaseNotesPage() {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="alert-info">
        <strong>Current Version:</strong> <span className="mono">v{releasesData.currentVersion}</span> — All
        release notes reflect verified local changes only.
      </div>

      {releasesData.releases.map((rel) => (
        <div key={rel.version} className="card">
          <div className="toolbar" style={{ marginBottom: 8 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <span className="badge badge-resolved mono">v{rel.version}</span>
              <h2 style={{ margin: 0, fontSize: "1.1rem" }}>{rel.title}</h2>
            </div>
            <span className="mono" style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
              {rel.date}
            </span>
          </div>

          <ReleaseSection title="New Features" items={rel.new_features} />
          <ReleaseSection title="Improvements" items={rel.improvements} />
          <ReleaseSection title="Bug Fixes" items={rel.bug_fixes} />
          <ReleaseSection title="Security Updates" items={rel.security_updates} />
        </div>
      ))}
    </div>
  );
}
