"use client";
import React, { useState } from "react";
import { apiRequest } from "../api";
import BrandLogo from "../components/BrandLogo";

const DEMO_ACCOUNTS = [
  { label: "Employee", email: "employee@resolvanta.local", pass: "EmployeePass123!" },
  { label: "Support Engineer", email: "engineer@resolvanta.local", pass: "EngineerPass123!" },
  { label: "Administrator", email: "admin@resolvanta.local", pass: "AdminPass123!" },
];

export default function LoginPage({ onLogin }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const user = await apiRequest("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      onLogin(user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-wrapper">
      <div className="login-card">
        <div style={{ marginBottom: 20 }}>
          <BrandLogo variant="full" />
        </div>

        {error && <div className="alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="field">
            <label htmlFor="login-email">Email</label>
            <input
              id="login-email"
              className="input"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@resolvanta.local"
            />
          </div>
          <div className="field">
            <label htmlFor="login-password">Password</label>
            <input
              id="login-password"
              className="input"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
            />
          </div>
          <button
            type="submit"
            className="btn btn-primary"
            style={{ width: "100%", marginTop: 6 }}
            disabled={loading}
          >
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div style={{ marginTop: 20, borderTop: "1px solid var(--border-color)", paddingTop: 14 }}>
          <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginBottom: 8 }}>
            Local Development Test Accounts (click to fill):
          </div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.label}
                type="button"
                className="btn"
                style={{ fontSize: "0.76rem", padding: "5px 9px" }}
                onClick={() => {
                  setEmail(acc.email);
                  setPassword(acc.pass);
                }}
              >
                {acc.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
