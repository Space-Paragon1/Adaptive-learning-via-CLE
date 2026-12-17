import "@fontsource/zilla-slab/600.css";
import "@fontsource/zilla-slab/700.css";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/500.css";
import "./globals.css";
import type { ReactNode } from "react";
import { AuthProvider } from "../context/AuthContext";
import Monitoring from "../components/Monitoring";

export const metadata = {
  title: "Adaptive Load Tutor",
  description: "Adaptive learning via cognitive load estimation",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-board font-sans text-body text-chalk" suppressHydrationWarning>
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-control focus:bg-butter focus:px-3 focus:py-2 focus:text-butter-ink"
        >
          Skip to main content
        </a>
        <Monitoring />
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
