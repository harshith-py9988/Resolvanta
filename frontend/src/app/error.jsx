"use client";

export default function ErrorBoundary({ error, reset }) {
  return (
    <div className="login-wrapper" style={{ color: "var(--cloud-white)", flexDirection: "column", gap: 12 }}>
      <h2 style={{ margin: 0 }}>Something went wrong</h2>
      <p style={{ color: "var(--silver-sage)", margin: 0 }}>
        {error?.message || "An unexpected frontend error occurred."}
      </p>
      <button type="button" className="btn btn-primary" onClick={() => reset()}>
        Try Again
      </button>
    </div>
  );
}
