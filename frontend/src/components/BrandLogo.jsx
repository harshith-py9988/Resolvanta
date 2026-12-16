import React from "react";

export function BrandIcon({ size = 32 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-label="Resolvanta logo mark"
    >
      <defs>
        <linearGradient id="resv-bg" x1="0" y1="0" x2="40" y2="40" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#161B2B" />
          <stop offset="100%" stopColor="#262254" />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="11" fill="url(#resv-bg)" />
      <rect x="1.5" y="1.5" width="37" height="37" rx="9.5" stroke="#6156C8" strokeOpacity="0.65" strokeWidth="1.5" />
      <path
        d="M11 14L16 19L11 24"
        stroke="#B9B2F5"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M17.5 24H21"
        stroke="#F7F6FC"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <path
        d="M21 19.5L25 23.5L31 14.5"
        stroke="#16866D"
        strokeWidth="2.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default function BrandLogo({ variant = "wordmark", dark = false }) {
  const titleColor = dark ? "#F7F6FC" : "var(--text-primary, #161B2B)";
  const accentColor = dark ? "#B9B2F5" : "var(--indigo, #6156C8)";
  const subColor = dark ? "#B9B2F5" : "var(--slate, #667085)";

  if (variant === "icon") {
    return <BrandIcon size={32} />;
  }

  return (
    <div style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
      <BrandIcon size={variant === "full" ? 38 : 32} />
      <div>
        <div
          style={{
            fontFamily: 'var(--font-brand, "Outfit", sans-serif)',
            fontWeight: 800,
            fontSize: variant === "full" ? "1.32rem" : "1.12rem",
            letterSpacing: "-0.03em",
            lineHeight: 1.05,
            color: titleColor,
          }}
        >
          Resolv<span style={{ color: accentColor }}>anta</span>
        </div>
        {variant === "full" && (
          <div style={{ fontSize: "0.75rem", color: subColor, marginTop: 2, fontWeight: 500 }}>
            IT Service Desk &amp; Incident Management
          </div>
        )}
      </div>
    </div>
  );
}
