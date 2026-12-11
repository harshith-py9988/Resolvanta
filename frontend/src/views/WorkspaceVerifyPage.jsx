"use client";

import React, { useEffect, useRef, useState } from "react";
import { ShieldCheck, RefreshCw, ArrowLeft } from "lucide-react";
import { apiRequest } from "../api";
import BrandLogo from "../components/BrandLogo";
import { navigate } from "../router";

const TURNSTILE_SCRIPT_ID = "cf-turnstile-api-script";

export default function WorkspaceVerifyPage({ targetPath = "/workspace", onVerified }) {
  const widgetRef = useRef(null);
  const widgetIdRef = useRef(null);
  const [stage, setStage] = useState("loading"); // loading | challenge | verifying | error
  const [statusText, setStatusText] = useState("Checking security configuration...");
  const [errorMsg, setErrorMsg] = useState("");
  const [config, setConfig] = useState(null);

  async function submitSessionInit(turnstileToken) {
    setStage("verifying");
    setErrorMsg("");
    setStatusText("Verifying token and initializing isolated guest workspace...");
    try {
      const guest = await apiRequest("/api/guest/session", {
        method: "POST",
        body: JSON.stringify({ turnstile_token: turnstileToken || null }),
      });
      setStatusText("Verified! Opening your workspace...");
      if (onVerified) onVerified(guest);
    } catch (err) {
      setStage("error");
      setErrorMsg(err.message || "Verification failed. Please retry.");
      setStatusText("Verification could not be completed.");
    }
  }

  function renderWidget(cfg) {
    if (!widgetRef.current || !window.turnstile || !cfg?.site_key) return;
    if (widgetIdRef.current !== null) {
      try {
        window.turnstile.remove(widgetIdRef.current);
      } catch {
        // ignore
      }
      widgetIdRef.current = null;
    }
    setStage("challenge");
    setStatusText("Complete the Cloudflare Turnstile check to continue.");
    widgetIdRef.current = window.turnstile.render(widgetRef.current, {
      sitekey: cfg.site_key,
      action: cfg.action || "workspace_entry",
      theme: "dark",
      size: widgetRef.current.clientWidth < 300 ? "compact" : "normal",
      callback: (token) => submitSessionInit(token),
      "expired-callback": () => {
        setStage("error");
        setErrorMsg("Verification token expired. Please retry.");
      },
      "error-callback": () => {
        setStage("error");
        setErrorMsg("Turnstile widget encountered a network error. Please retry.");
      },
    });
  }

  useEffect(() => {
    let cancelled = false;
    apiRequest("/api/guest/challenge-config")
      .then((cfg) => {
        if (cancelled) return;
        setConfig(cfg);
        if (!cfg.enabled) {
          submitSessionInit(null);
          return;
        }
        if (window.turnstile) {
          renderWidget(cfg);
          return;
        }
        let script = document.getElementById(TURNSTILE_SCRIPT_ID);
        if (!script) {
          script = document.createElement("script");
          script.id = TURNSTILE_SCRIPT_ID;
          script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
          script.async = true;
          script.defer = true;
          document.head.appendChild(script);
        }
        script.addEventListener("load", () => {
          if (!cancelled) renderWidget(cfg);
        });
        script.addEventListener("error", () => {
          if (!cancelled) {
            setStage("error");
            setErrorMsg("Unable to load Cloudflare Turnstile. Check your connection and retry.");
          }
        });
      })
      .catch((err) => {
        if (!cancelled) {
          setStage("error");
          setErrorMsg(err.message || "Unable to load verification settings.");
        }
      });

    return () => {
      cancelled = true;
      if (widgetIdRef.current !== null && window.turnstile) {
        try {
          window.turnstile.remove(widgetIdRef.current);
        } catch {
          // ignore
        }
      }
    };
  }, []);

  function handleRetry() {
    setErrorMsg("");
    if (widgetIdRef.current !== null && window.turnstile) {
      setStage("challenge");
      setStatusText("Retrying verification...");
      window.turnstile.reset(widgetIdRef.current);
    } else if (config && window.turnstile) {
      renderWidget(config);
    } else {
      window.location.reload();
    }
  }

  return (
    <main className="verify-backdrop" aria-labelledby="verify-heading">
      <div className="verify-grid-pattern" aria-hidden="true" />
      <section className="verify-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 18 }}>
          <BrandLogo variant="wordmark" dark />
          <span className="badge badge-resolved" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <ShieldCheck size={14} /> Turnstile Gate
          </span>
        </div>

        <h1 id="verify-heading" style={{ margin: "0 0 8px", fontSize: "1.5rem", color: "var(--cloud-white)" }}>
          Secure Workspace Entry
        </h1>
        <p style={{ margin: "0 0 16px", color: "var(--silver-sage)", fontSize: "0.9rem", lineHeight: 1.55 }}>
          Resolvanta creates a private, login-free guest workspace for <span className="mono">{targetPath}</span>.
          Please complete one quick human check to protect diagnostics and AI limits from automated misuse.
        </p>

        <div className="verify-steps" aria-label="Verification steps">
          <div className={`verify-step ${stage === "loading" ? "active" : ""}`}>1. Session Check</div>
          <div className={`verify-step ${stage === "challenge" ? "active" : ""}`}>2. Turnstile</div>
          <div className={`verify-step ${stage === "verifying" ? "active" : ""}`}>3. Workspace</div>
        </div>

        <div className="verify-progress" role="status" aria-live="polite">
          <span className={`verify-dot ${stage === "verifying" ? "pulse" : stage === "error" ? "err" : "ok"}`} />
          <span role="status">{statusText}</span>
        </div>

        <div
          ref={widgetRef}
          style={{ minHeight: 68, display: "flex", alignItems: "center", justifyContent: "center", margin: "16px 0" }}
          aria-label="Cloudflare Turnstile verification widget"
        />

        {errorMsg && (
          <div className="alert-error" role="alert" style={{ marginBottom: 14 }}>
            {errorMsg}
          </div>
        )}

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <button type="button" className="btn btn-secondary" onClick={() => navigate("/")}>
            <ArrowLeft size={15} /> Back to Homepage
          </button>
          {stage === "error" && (
            <button type="button" className="btn btn-primary" onClick={handleRetry}>
              <RefreshCw size={15} /> Retry Verification
            </button>
          )}
        </div>

        <p style={{ margin: "16px 0 0", fontSize: "0.76rem", color: "var(--silver-sage)", borderTop: "1px solid rgba(148,163,184,0.2)", paddingTop: 12 }}>
          Privacy: No account, email, password, or personal profile is collected. Your session cookie is HttpOnly and isolated.
        </p>
      </section>
    </main>
  );
}
