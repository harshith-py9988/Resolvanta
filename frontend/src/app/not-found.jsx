"use client";

import { navigate } from "../router";

export default function NotFound() {
  return (
    <div className="login-wrapper" style={{ color: "var(--cloud-white)", flexDirection: "column", gap: 12 }}>
      <h1 style={{ margin: 0 }}>404 — Page Not Found</h1>
      <p style={{ color: "var(--silver-sage)", margin: 0 }}>
        The requested Resolvanta route does not exist.
      </p>
      <div style={{ display: "flex", gap: 10 }}>
        <button type="button" className="btn btn-primary" onClick={() => navigate("/")}>
          Public Homepage
        </button>
        <button type="button" className="btn btn-secondary" onClick={() => navigate("/workspace")}>
          Launch Workspace
        </button>
      </div>
    </div>
  );
}
