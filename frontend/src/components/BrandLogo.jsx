import React from "react";

export function BrandIcon({ size = 30 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-label="Resolvanta logo mark"
    >
      <rect width="40" height="40" rx="10" fill="#10151D" />
      <rect x="1.5" y="1.5" width="37" height="37" rx="8.5" stroke="#263844" strokeWidth="1.5" />
      <path
        d="M10.5 14.5L15 19L10.5 23.5"
        stroke="#F0F5F3"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M17 23.5H20.5"
        stroke="#7ADCC4"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <path
        d="M20.5 19L24.5 23L31 14"
        stroke="#C9F5AD"
        strokeWidth="2.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default function BrandLogo({ variant = "wordmark", dark = true }) {
  const titleColor = dark ? "var(--cloud-white, #F0F5F3)" : "#10151D";
  const subColor = dark ? "var(--silver-sage, #A0B5B5)" : "#44585D";

  if (variant === "icon") {
    return <BrandIcon size={30} />;
  }

  return (
    <div style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
      <BrandIcon size={variant === "full" ? 38 : 30} />
      <div>
        <div
          style={{
            fontFamily: '"Plus Jakarta Sans", sans-serif',
            fontWeight: 800,
            fontSize: variant === "full" ? "1.28rem" : "1.06rem",
            letterSpacing: "-0.025em",
            lineHeight: 1.1,
            color: titleColor,
          }}
        >
          Resolv<span style={{ color: dark ? "var(--seafoam, #7ADCC4)" : "#18242C" }}>anta</span>
        </div>
        {variant === "full" && (
          <div style={{ fontSize: "0.76rem", color: subColor, marginTop: 2 }}>
            IT Service Desk &amp; Incident Management
          </div>
        )}
      </div>
    </div>
  );
}
