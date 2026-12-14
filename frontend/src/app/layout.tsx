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
        <Monitoring />
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
