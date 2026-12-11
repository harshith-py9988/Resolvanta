import "@fontsource/plus-jakarta-sans/800.css";
import "@fontsource/sora/600.css";
import "@fontsource/dm-sans/400.css";
import "@fontsource/dm-sans/500.css";
import "@fontsource/dm-sans/600.css";
import "@fontsource/dm-sans/700.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/500.css";
import "../styles.css";

export const metadata = {
  title: "Resolvanta — IT Service Desk, Live Diagnostics & Incident Management",
  description:
    "Simple, secure IT Service Desk for incident management, live website checks (DNS, SSL/TLS, HTTP), Knowledge Base runbooks, and SLA analytics.",
  icons: {
    icon: "/favicon.svg",
  },
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
