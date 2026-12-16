"use client";
import React, { useEffect, useRef, useState } from "react";
import {
  Bot,
  Check,
  ChevronDown,
  Copy,
  Info,
  Maximize2,
  Minimize2,
  RotateCcw,
  Send,
  Square,
  Trash2,
  X,
} from "lucide-react";
import { apiRequest } from "../api";

const SUGGESTED_QUESTIONS = [
  "User connected to Wi-Fi but cannot open websites (DNS)",
  "Workstation has 169.254.x.x APIPA IP address",
  "VPN hangs at connecting from hotel Wi-Fi",
  "How do I complete an incident lifecycle?",
];

const PREFS_KEY = "resolvanta_ai_prefs";
const HISTORY_KEY = "resolvanta_ai_history_v2";
const INITIAL_BOT_MSG = {
  role: "bot",
  text: "Hello! I am Resolve AI. Ask me about IT troubleshooting, diagnostic commands, or navigating Resolvanta.",
  response_source: "Local Conversational",
  references: [],
};
const ALL_REASONING = ["Instant", "Medium", "High", "Extra High"];

const FALLBACK_EXPLANATIONS = {
  verification_required: "Launch Workspace and complete the Cloudflare check to use external AI; answered with Local KB.",
  external_disabled: "External AI is disabled in backend settings; answered locally.",
  local_provider_selected: "Local KB selected; external providers were not called.",
  missing_configuration: "Selected provider is missing an API key or model configuration.",
  free_tier_unverified: "Gemini free-tier project confirmation is not enabled in backend settings; answered with Local KB.",
  free_catalog_unavailable: "Could not load free-tier model list from provider; answered with Local KB.",
  invalid_credentials: "Provider rejected API credentials; answered with Local KB.",
  payment_required: "Provider requires paid credits; billing is never enabled automatically.",
  quota_exhausted: "Provider rate/quota limit reached; answered with Local KB.",
  cooldown_active: "Provider is in temporary cooldown after rate/availability error; answered with Local KB.",
  unsupported_model: "Selected model is unsupported or not on the free tier; answered with Local KB.",
  timeout: "External provider timed out; answered with Local KB.",
  provider_unavailable: "External provider is temporarily unavailable (5xx); answered with Local KB.",
  provider_failure: "External provider returned an error; answered with Local KB.",
};

function renderInlineMarkdown(text) {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
      return (
        <code key={i} className="mono" style={{ background: "#0B0F15", padding: "1px 5px", borderRadius: 4, fontSize: "0.8em", color: "var(--soft-lime)" }}>
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length >= 4) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    return <React.Fragment key={i}>{part}</React.Fragment>;
  });
}

function MarkdownMessage({ text, onCopyCode, copiedKey }) {
  const segments = String(text || "").split(/(```[\s\S]*?```)/g);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      {segments.map((seg, idx) => {
        if (seg.startsWith("```") && seg.endsWith("```")) {
          const inner = seg.slice(3, -3);
          const firstNl = inner.indexOf("\n");
          const lang = firstNl > -1 ? inner.slice(0, firstNl).trim() || "text" : "text";
          const code = firstNl > -1 ? inner.slice(firstNl + 1).trimEnd() : inner.trim();
          const key = `code-${idx}`;
          return (
            <div key={idx} className="ai-code-block">
              <div className="ai-code-header">
                <span className="mono">{lang}</span>
                <button
                  type="button"
                  onClick={() => onCopyCode(code, key)}
                  style={{ background: "none", border: "none", color: "var(--seafoam)", cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 4, fontSize: "0.7rem" }}
                >
                  {copiedKey === key ? <Check size={12} /> : <Copy size={12} />}
                  {copiedKey === key ? "Copied" : "Copy"}
                </button>
              </div>
              <pre>{code}</pre>
            </div>
          );
        }
        const lines = seg.split("\n");
        return (
          <div key={idx} style={{ display: "flex", flexDirection: "column", gap: 3 }}>
            {lines.map((line, lIdx) => {
              const trimmed = line.trim();
              if (!trimmed) return <div key={lIdx} style={{ height: 4 }} />;
              if (trimmed.startsWith("### ")) {
                return <div key={lIdx} style={{ fontWeight: 700, color: "var(--seafoam)", marginTop: 4 }}>{renderInlineMarkdown(trimmed.slice(4))}</div>;
              }
              if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
                return <div key={lIdx} style={{ paddingLeft: 10 }}>• {renderInlineMarkdown(trimmed.slice(2))}</div>;
              }
              return <div key={lIdx}>{renderInlineMarkdown(line)}</div>;
            })}
          </div>
        );
      })}
    </div>
  );
}

export default function FloatingResolveAi({ open, onToggle }) {
  const [statusInfo, setStatusInfo] = useState(null);
  const [expanded, setExpanded] = useState(false);
  const [selectorOpen, setSelectorOpen] = useState(false);
  const [quotaOpen, setQuotaOpen] = useState(false);
  const [openInfoIdx, setOpenInfoIdx] = useState(null);
  const [copiedKey, setCopiedKey] = useState("");

  const [providerChoice, setProviderChoice] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem(PREFS_KEY) || "{}").provider || "auto";
    } catch {
      return "auto";
    }
  });
  const [modelChoice, setModelChoice] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem(PREFS_KEY) || "{}").model || "";
    } catch {
      return "";
    }
  });
  const [reasoningChoice, setReasoningChoice] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem(PREFS_KEY) || "{}").reasoning || "Instant";
    } catch {
      return "Instant";
    }
  });

  const [input, setInput] = useState("");
  const [messages, setMessages] = useState(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem(HISTORY_KEY) || "null");
      if (Array.isArray(saved) && saved.length > 0) return saved.slice(-30);
    } catch {
      // Ignore storage errors
    }
    return [INITIAL_BOT_MSG];
  });
  const [loading, setLoading] = useState(false);
  const [lastQuery, setLastQuery] = useState("");
  const [error, setError] = useState("");
  const messagesEndRef = useRef(null);
  const abortRef = useRef(null);

  useEffect(() => {
    if (open && !statusInfo) {
      apiRequest("/api/ai/status").then(setStatusInfo).catch(() => {});
    }
  }, [open, statusInfo]);

  useEffect(() => {
    try {
      sessionStorage.setItem(
        PREFS_KEY,
        JSON.stringify({ provider: providerChoice, model: modelChoice, reasoning: reasoningChoice })
      );
    } catch {
      // Ignore storage errors
    }
  }, [providerChoice, modelChoice, reasoningChoice]);

  useEffect(() => {
    try {
      sessionStorage.setItem(HISTORY_KEY, JSON.stringify(messages.slice(-30)));
    } catch {
      // Ignore storage errors
    }
  }, [messages]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  useEffect(() => {
    function onKeyDown(e) {
      if (e.key === "Escape" && open) {
        if (selectorOpen) setSelectorOpen(false);
        else onToggle(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, selectorOpen, onToggle]);

  const effectiveProvider =
    providerChoice === "auto"
      ? statusInfo?.external_enabled
        ? statusInfo?.configured_provider || "local"
        : "local"
      : providerChoice;

  const availableModels = statusInfo?.catalog?.[effectiveProvider]?.length
    ? statusInfo.catalog[effectiveProvider]
    : [{ id: "local_kb_tfidf", label: "Local KB (TF-IDF Offline)", supported_reasoning: [] }];

  const activeModelObj =
    availableModels.find((m) => m.id === modelChoice) || availableModels[0];
  const supportedReasoning = activeModelObj.supported_reasoning || [];
  const effectiveReasoning = supportedReasoning.includes(reasoningChoice)
    ? reasoningChoice
    : supportedReasoning[0] || "Instant";

  const headerStatusText = (() => {
    if (!statusInfo) return "Checking AI status...";
    if (providerChoice === "local") return "Local KB Mode (Offline)";
    if (!statusInfo.external_enabled) return "External AI Disabled — Local KB";
    const provLabel = effectiveProvider === "gemini" ? "Gemini" : effectiveProvider === "openrouter" ? "OpenRouter" : "Local KB";
    return providerChoice === "auto"
      ? `Auto -> ${provLabel} (${activeModelObj.id})`
      : `${provLabel} (${activeModelObj.id})`;
  })();

  function copyText(txt, key) {
    navigator.clipboard?.writeText(txt).then(() => {
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(""), 1400);
    }).catch(() => {});
  }

  function stopGeneration() {
    abortRef.current?.abort();
    abortRef.current = null;
    setLoading(false);
  }

  async function sendMessage(textOverride) {
    const q = (textOverride ?? input).trim();
    if (!q || loading) return;
    setError("");
    setSelectorOpen(false);
    setLastQuery(q);
    if (!textOverride) setInput("");

    const historyPayload = messages
      .slice(1)
      .slice(-6)
      .map((m) => ({
        role: m.role === "user" ? "user" : "assistant",
        content: String(m.text || "").slice(0, 900),
      }));

    setMessages((prev) => [...prev, { role: "user", text: q }]);
    setLoading(true);
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const res = await apiRequest("/api/ai/chat", {
        method: "POST",
        signal: controller.signal,
        body: JSON.stringify({
          message: q,
          provider: providerChoice,
          model: effectiveProvider === "local" || !availableModels.some((m) => m.id === modelChoice) ? null : modelChoice,
          reasoning: effectiveReasoning,
          history: historyPayload,
        }),
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "bot",
          text: res.reply,
          mode: res.mode,
          provider: res.provider,
          response_source: res.response_source || "Local KB",
          model_name: res.model_name || null,
          reasoning_level: res.reasoning_level || null,
          latency_ms: res.latency_ms ?? null,
          token_usage: res.token_usage || null,
          http_status: res.http_status ?? null,
          provider_error: res.provider_error || null,
          fallback_reason: res.fallback_reason || null,
          provider_attempts: res.provider_attempts || [],
          references: res.references || [],
          action_trace: res.action_trace || [],
        },
      ]);
      if (res.mode === "external_ai" || res.fallback_reason) {
        apiRequest("/api/ai/status").then(setStatusInfo).catch(() => {});
      }
    } catch (err) {
      if (err.name === "AbortError") {
        setError("Generation stopped.");
      } else {
        setError(err.message || "Unable to reach Resolve AI right now.");
      }
    } finally {
      abortRef.current = null;
      setLoading(false);
    }
  }

  function clearChat() {
    setError("");
    setOpenInfoIdx(null);
    const reset = [
      {
        role: "bot",
        text: "Conversation cleared. Ask any IT troubleshooting or Knowledge Base question.",
        response_source: "Local Conversational",
        references: [],
      },
    ];
    setMessages(reset);
    try {
      sessionStorage.setItem(HISTORY_KEY, JSON.stringify(reset));
    } catch {
      // Ignore storage errors
    }
  }

  return (
    <>
      <button
        type="button"
        className="ai-fab"
        aria-expanded={open}
        aria-label={open ? "Close Resolve AI" : "Open Resolve AI"}
        onClick={() => onToggle(!open)}
      >
        <Bot size={18} color="#B9B2F5" />
        <span>Resolve AI</span>
      </button>

      {open && (
        <section
          className={`ai-drawer ${expanded ? "ai-drawer-expanded" : ""}`}
          role="dialog"
          aria-label="Resolve AI Assistant"
        >
          <div className="ai-drawer-header">
            <div style={{ minWidth: 0 }}>
              <div style={{ fontWeight: 700, fontSize: "0.9rem", display: "flex", alignItems: "center", gap: 6 }}>
                <Bot size={16} color="#B9B2F5" /> Resolve AI
              </div>
              <div className="mono" style={{ fontSize: "0.68rem", color: "var(--seafoam)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                {headerStatusText}
              </div>
            </div>
            <div style={{ display: "flex", gap: 4, alignItems: "center", flexShrink: 0 }}>
              <button
                type="button"
                className={`ai-pill-btn ${quotaOpen ? "active" : ""}`}
                style={{ padding: "4px 9px", fontSize: "0.7rem" }}
                onClick={() => setQuotaOpen((v) => !v)}
                aria-expanded={quotaOpen}
                title="View Free Tier quota and availability"
              >
                Free Tier
              </button>
              <button
                type="button"
                className="mobile-menu-btn"
                style={{ display: "inline-flex", padding: "5px 6px" }}
                onClick={() => setExpanded((v) => !v)}
                title={expanded ? "Restore size" : "Expand chat"}
                aria-label={expanded ? "Restore chat size" : "Expand chat"}
              >
                {expanded ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
              </button>
              <button
                type="button"
                className="mobile-menu-btn"
                style={{ display: "inline-flex", padding: "5px 6px" }}
                onClick={clearChat}
                title="Clear conversation"
                aria-label="Clear conversation"
              >
                <Trash2 size={14} />
              </button>
              <button
                type="button"
                className="mobile-menu-btn"
                style={{ display: "inline-flex", padding: "5px 6px" }}
                onClick={() => onToggle(false)}
                title="Close Resolve AI"
                aria-label="Close Resolve AI"
              >
                <X size={15} />
              </button>
            </div>
          </div>

          {quotaOpen && statusInfo && (
            <div className="mono" style={{ padding: "8px 12px", background: "#0B0F15", borderBottom: "1px solid var(--border-dark)", fontSize: "0.68rem", color: "var(--silver-sage)", display: "flex", flexDirection: "column", gap: 4 }}>
              <div style={{ color: "var(--cloud-white)", fontWeight: 600 }}>Provider Quotas (Free Tier)</div>
              <div>
                OpenRouter: {statusInfo.provider_quota?.openrouter?.availability || "Unknown"}
                {statusInfo.provider_quota?.openrouter?.headers?.remaining_requests != null
                  ? ` | Remaining: ${statusInfo.provider_quota.openrouter.headers.remaining_requests}`
                  : " | Remaining: Not reported"}
                {statusInfo.provider_quota?.openrouter?.headers?.reset_requests
                  ? ` | Reset: ${statusInfo.provider_quota.openrouter.headers.reset_requests}`
                  : ""}
              </div>
              <div>
                Gemini: {statusInfo.provider_quota?.gemini?.availability || "Unknown"}
                {statusInfo.provider_quota?.gemini?.headers?.remaining_requests != null
                  ? ` | Remaining: ${statusInfo.provider_quota.gemini.headers.remaining_requests}`
                  : " | Remaining: Not reported by API"}
              </div>
              <div style={{ color: "var(--seafoam)" }}>
                App-Local Rate Limit: {statusInfo.rate_limit} req / {statusInfo.window_seconds}s
              </div>
            </div>
          )}

          <div className="ai-drawer-messages">
            {messages.map((m, idx) => (
              <div key={idx} className={`ai-msg ${m.role === "user" ? "ai-msg-user" : "ai-msg-bot"}`}>
                {m.role === "user" ? (
                  <div>{m.text}</div>
                ) : (
                  <>
                    <MarkdownMessage text={m.text} onCopyCode={copyText} copiedKey={copiedKey} />
                    <div style={{ marginTop: 8, paddingTop: 6, borderTop: "1px solid rgba(255,255,255,0.06)", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                      <span className="mono" style={{ fontSize: "0.68rem", color: "var(--silver-sage)" }}>
                        {m.response_source || "Local KB"}
                        {m.model_name ? ` • ${m.model_name}` : ""}
                        {m.fallback_reason ? " (Fallback)" : ""}
                      </span>
                      <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                        <button
                          type="button"
                          onClick={() => copyText(m.text, `msg-${idx}`)}
                          title="Copy response"
                          aria-label="Copy response"
                          style={{ background: "none", border: "none", color: "var(--silver-sage)", cursor: "pointer", padding: 2 }}
                        >
                          {copiedKey === `msg-${idx}` ? <Check size={13} color="#7ADCC4" /> : <Copy size={13} />}
                        </button>
                        {idx === messages.length - 1 && lastQuery && (
                          <button
                            type="button"
                            onClick={() => sendMessage(lastQuery)}
                            title="Retry"
                            aria-label="Retry last question"
                            style={{ background: "none", border: "none", color: "var(--silver-sage)", cursor: "pointer", padding: 2 }}
                          >
                            <RotateCcw size={13} />
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => setOpenInfoIdx(openInfoIdx === idx ? null : idx)}
                          title="Response diagnostics"
                          aria-label="Toggle response diagnostics"
                          style={{ background: "none", border: "none", color: openInfoIdx === idx ? "var(--seafoam)" : "var(--silver-sage)", cursor: "pointer", padding: 2 }}
                        >
                          <Info size={13} />
                        </button>
                      </div>
                    </div>
                    {openInfoIdx === idx && (
                      <div className="mono" style={{ marginTop: 6, padding: "6px 8px", borderRadius: 6, background: "#0B0F15", fontSize: "0.68rem", color: "var(--silver-sage)", display: "flex", flexDirection: "column", gap: 2 }}>
                        <div>Source: {m.response_source}{m.model_name ? ` | Model: ${m.model_name}` : ""}</div>
                        {m.reasoning_level && <div>Reasoning: {m.reasoning_level}</div>}
                        {m.latency_ms != null && <div>Latency: {m.latency_ms}ms{m.token_usage?.total_tokens != null ? ` | Tokens: ${m.token_usage.total_tokens}` : ""}</div>}
                        {m.fallback_reason && (
                          <div style={{ color: "#f6c177" }}>
                            Fallback ({m.fallback_reason}{m.provider_attempts?.[0]?.http_status ? `, HTTP ${m.provider_attempts[0].http_status}` : ""}): {m.mode === "external_ai" || ["OpenRouter", "Gemini"].includes(m.response_source) ? "Answered by " + m.response_source + " after the first provider was unavailable." : m.provider_error || FALLBACK_EXPLANATIONS[m.fallback_reason] || "Answered using Local KB."}
                          </div>
                        )}
                        {(m.references || []).length > 0 && (
                          <div>Refs: {m.references.map((r) => r.title).join(", ")}</div>
                        )}
                      </div>
                    )}
                  </>
                )}
              </div>
            ))}

            {loading && (
              <div className="ai-msg ai-msg-bot mono" style={{ color: "var(--seafoam)", fontSize: "0.8rem" }}>
                Generating response ({effectiveProvider === "local" ? "Local KB" : activeModelObj.id})...
              </div>
            )}

            {error && (
              <div className="alert-error" style={{ marginBottom: 0 }}>
                <div>{error}</div>
                {lastQuery && (
                  <button
                    type="button"
                    className="btn"
                    style={{ marginTop: 6, padding: "4px 8px", fontSize: "0.75rem" }}
                    onClick={() => sendMessage(lastQuery)}
                  >
                    <RotateCcw size={12} /> Retry
                  </button>
                )}
              </div>
            )}

            {messages.length <= 2 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 2 }}>
                {SUGGESTED_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => sendMessage(q)}
                    disabled={loading}
                    style={{
                      background: "var(--deep-slate)",
                      border: "1px solid var(--border-dark)",
                      color: "var(--silver-sage)",
                      borderRadius: 999,
                      padding: "4px 10px",
                      fontSize: "0.72rem",
                      cursor: "pointer",
                      textAlign: "left",
                    }}
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          <form
            className="ai-composer-wrap"
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
          >
            {selectorOpen && (
              <div className="ai-popover" role="region" aria-label="Model and Reasoning Selector" style={{ maxHeight: 360, overflowY: "auto" }}>
                <div>
                  <div className="mono" style={{ fontSize: "0.68rem", color: "var(--silver-sage)", marginBottom: 4 }}>Provider</div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                    {[
                      { id: "auto", label: "Auto", disabled: false },
                      { id: "openrouter", label: "OpenRouter", disabled: !statusInfo?.providers_configured?.openrouter || !statusInfo?.external_enabled },
                      { id: "gemini", label: "Gemini", disabled: !statusInfo?.providers_configured?.gemini || !statusInfo?.external_enabled },
                      { id: "local", label: "Local KB", disabled: false },
                    ].map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        disabled={p.disabled}
                        className={`ai-pill-btn ${providerChoice === p.id ? "active" : ""}`}
                        onClick={() => {
                          setProviderChoice(p.id);
                          setModelChoice("");
                        }}
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="mono" style={{ fontSize: "0.68rem", color: "var(--silver-sage)", marginBottom: 4 }}>Model (Free Tier)</div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 4, maxHeight: 170, overflowY: "auto", paddingRight: 2 }}>
                    {availableModels.map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        className={`ai-pill-btn ${activeModelObj.id === m.id ? "active" : ""}`}
                        style={{ justifyContent: "space-between", width: "100%", borderRadius: 8, padding: "6px 8px" }}
                        onClick={() => setModelChoice(m.id)}
                      >
                        <span>{m.label}</span>
                        <span className="mono" style={{ fontSize: "0.65rem", color: "var(--seafoam)" }}>{m.id}</span>
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="mono" style={{ fontSize: "0.68rem", color: "var(--silver-sage)", marginBottom: 4 }}>
                    Reasoning {supportedReasoning.length === 0 ? "(Not used by Local KB)" : ""}
                  </div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                    {ALL_REASONING.map((lvl) => {
                      const supported = supportedReasoning.includes(lvl);
                      return (
                        <button
                          key={lvl}
                          type="button"
                          disabled={!supported}
                          className={`ai-pill-btn ${supported && effectiveReasoning === lvl ? "active" : ""}`}
                          onClick={() => setReasoningChoice(lvl)}
                        >
                          {lvl}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

            <div className="ai-composer">
              <textarea
                rows={2}
                placeholder="Ask Resolve AI anything..."
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    sendMessage();
                  }
                }}
                minLength={2}
                maxLength={1000}
                aria-label="Message Resolve AI"
              />
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, minWidth: 0 }}>
                <button
                  type="button"
                  className="ai-pill-btn"
                  style={{ minWidth: 0, flexShrink: 1, overflow: "hidden" }}
                  aria-expanded={selectorOpen}
                  aria-label="Select AI provider, model, and reasoning"
                  onClick={() => setSelectorOpen((v) => !v)}
                >
                  <span className="mono" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {effectiveProvider === "local" ? "Local KB" : `${activeModelObj.id} • ${effectiveReasoning}`}
                  </span>
                  <ChevronDown size={12} style={{ flexShrink: 0 }} />
                </button>

                {loading ? (
                  <button
                    type="button"
                    className="btn"
                    style={{ padding: "6px 10px", fontSize: "0.75rem" }}
                    onClick={stopGeneration}
                    aria-label="Stop generation"
                  >
                    <Square size={12} /> Stop
                  </button>
                ) : (
                  <button
                    type="submit"
                    className="btn-lime"
                    style={{ padding: "6px 11px" }}
                    disabled={input.trim().length < 2}
                    aria-label="Send message"
                  >
                    <Send size={14} />
                  </button>
                )}
              </div>
            </div>
          </form>
        </section>
      )}
    </>
  );
}
