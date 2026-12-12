"use client";
import React, { useState } from "react";
import { ChevronDown } from "lucide-react";

const FAQS = [
  {
    q: "Do I need an account to use Resolvanta?",
    a: "No. When you click Launch Workspace, Cloudflare Turnstile checks that you are a real visitor and creates a private guest session for your browser. No email, password, or sign-up is needed.",
  },
  {
    q: "Can another visitor see my tickets or reports?",
    a: "No. Each guest session gets a separate random ID stored in an HttpOnly cookie. The backend filters all tickets, diagnostic reports, analytics, and CSV downloads strictly by your own session.",
  },
  {
    q: "How does Resolve AI protect my privacy?",
    a: "Simple greetings are handled locally. Technical questions use our Knowledge Base by default, or approved free-tier OpenRouter and Gemini models when enabled. When an external chat model is enabled, it receives a general question about a fixed support topic. Your message history and ticket details stay in Resolvanta.",
  },
  {
    q: "Why are some websites blocked or limited in Live Diagnostics?",
    a: "Tier 0 (guest mode) checks public websites for DNS, SSL/TLS, HTTP status, redirects, and security headers while blocking local, private, and internal IP addresses to prevent SSRF attacks. API Studio and Browser Checks require domain-ownership verification (DNS TXT or /.well-known file).",
  },
  {
    q: "What is SSRF protection in simple words?",
    a: "SSRF (Server-Side Request Forgery) protection stops a public website checker from being tricked into scanning private or internal servers. Resolvanta only allows public HTTP/HTTPS websites on ports 80 and 443.",
  },
  {
    q: "How is CSV export kept safe from Excel formula attacks?",
    a: "Any cell starting with =, +, -, @, tab, or a line break is prefixed with a single quote (') so spreadsheet apps treat it as plain text.",
  },
];

export default function FaqPage() {
  const [openIdx, setOpenIdx] = useState(0);

  return (
    <div className="site-container" style={{ padding: "56px 24px", maxWidth: 860 }}>
      <h1 style={{ fontSize: "2rem", color: "var(--cloud-white)", marginBottom: 8 }}>
        Frequently Asked Questions
      </h1>
      <p style={{ color: "var(--silver-sage)", marginBottom: 28 }}>
        Clear answers on guest privacy, live website checks, Resolve AI, and security.
      </p>

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {FAQS.map((item, idx) => {
          const open = openIdx === idx;
          return (
            <div key={item.q} className="faq-item">
              <button
                type="button"
                className="faq-trigger"
                onClick={() => setOpenIdx(open ? -1 : idx)}
                aria-expanded={open}
              >
                <span>{item.q}</span>
                <ChevronDown
                  size={18}
                  style={{
                    transform: open ? "rotate(180deg)" : "rotate(0deg)",
                    transition: "transform 0.2s",
                    flexShrink: 0,
                  }}
                />
              </button>
              {open && <div className="faq-body">{item.a}</div>}
            </div>
          );
        })}
      </div>
    </div>
  );
}
