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
      <div className="verify-shell">
        <aside className="verify-aside">
          <BrandLogo variant="full" dark />
          <h1 id="verify-heading" className="verify-aside-title">
            Isolated Guest Workspace
          </h1>
          <p className="verify-aside-copy">
            Entering <span className="mono">{targetPath}</span> initializes a private, login-free
            environment protected by Cloudflare Turnstile and strict session isolation.
          </p>
          <ul className="verify-perks">
            <li>26 realistic help desk tickets seeded per guest session</li>
            <li>Safe public website DNS, HTTP, and TLS diagnostics</li>
            <li>HttpOnly cookies, CSRF tokens, and zero personal data</li>
          </ul>
        </aside>

        <section className="verify-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 16 }}>
            <span className="mono" style={{ fontSize: "0.75rem", color: "#B9B2F5", fontWeight: 600 }}>
              HUMAN VERIFICATION GATEWAY
            </span>
            <span className="badge badge-resolved" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <ShieldCheck size={14} /> Turnstile
            </span>
          </div>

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
            style={{ minHeight: 68, display: "flex", alignItems: "center", justifyContent: "center", margin: "18px 0" }}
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
        </section>
      </div>
    </main>
  );
}
