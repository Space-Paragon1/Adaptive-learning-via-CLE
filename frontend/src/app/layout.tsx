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
      <body className="bg-slate-900 text-gray-200 min-h-screen" suppressHydrationWarning>
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-blue-600 focus:px-3 focus:py-2 focus:text-white"
        >
          Skip to main content
        </a>
        <Monitoring />
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
