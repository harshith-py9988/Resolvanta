import "@fontsource/plus-jakarta-sans/800.css";
import "@fontsource/sora/600.css";
import "@fontsource/dm-sans/400.css";
import "@fontsource/dm-sans/500.css";
import "@fontsource/dm-sans/600.css";
import "@fontsource/dm-sans/700.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/500.css";
import "../styles.css";
import { ThemeProvider } from "../components/ThemeProvider";
import { QueryProvider } from "../components/QueryProvider";

export const metadata = {
  title: "Resolvanta — IT Help Desk, Ticketing Queues & Live Diagnostics",
  description:
    "Modern IT Help Desk and Service Management platform with technician queues, SLA tracking, safe public website checks, Knowledge Base, and Resolve AI.",
  icons: {
    icon: "/favicon.svg",
  },
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>
        <ThemeProvider>
          <QueryProvider>{children}</QueryProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
