"use client";

import { useEffect, useRef, useState } from "react";
import { useAuth } from "../context/AuthContext";
import { errorMessage } from "../lib/api";
import { Banner, TickArc } from "./ui";

export default function AuthModal() {
  const { login, register } = useAuth();
  const [tab, setTab] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  // Start in the form: a screen reader announces the dialog and the field together.
  const emailRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    emailRef.current?.focus();
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (loading) return;
    setError("");
    setLoading(true);
    try {
      if (tab === "login") {
        await login(email, password);
      } else {
        await register(email, password, displayName);
      }
    } catch (err) {
      setError(errorMessage(err) || "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  const tabClass = (on: boolean) =>
    `flex-1 min-h-[44px] rounded-control text-small font-semibold transition-colors duration-150 ${
      on ? "bg-ledge text-chalk shadow-[inset_0_-3px_0_#F3D67C]" : "text-dust hover:text-chalk"
    }`;

  return (
    // The sign-in screen is the page's main area, so "Skip to main content" has somewhere to go.
    <main
      id="main"
      tabIndex={-1}
      className="flex min-h-screen flex-wrap items-center justify-center gap-x-24 gap-y-10 bg-board px-4 py-10 outline-none"
    >
      <div className="hidden flex-col items-center text-center lg:flex" aria-hidden="true">
        <TickArc score100={50} color="#F3D67C" track="#2C4439" size={540} strokeWidth={5} />
        <p className="mt-6 font-head text-[28px] font-semibold leading-[37px] text-chalk">
          Coding practice that adapts
          <br />
          to how hard you are thinking.
        </p>
      </div>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="auth-title"
        className="w-full max-w-[440px] rounded-panel border border-line bg-surface p-8 shadow-float"
      >
        <h1 id="auth-title" className="mb-6 text-center font-head text-title font-bold text-chalk">
          Adaptive Load Tutor
        </h1>

        <div className="mb-6 flex rounded-inset bg-board p-1" role="group" aria-label="Account">
          <button type="button" aria-pressed={tab === "login"} onClick={() => setTab("login")} className={tabClass(tab === "login")}>
            Login
          </button>
          <button
            type="button"
            aria-pressed={tab === "register"}
            onClick={() => setTab("register")}
            className={tabClass(tab === "register")}
          >
            Register
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4" aria-busy={loading}>
          {tab === "register" && (
            <label className="label">
              Display name
              <input
                type="text"
                placeholder="Display Name"
                autoComplete="nickname"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                required
                className="field mt-2 font-normal"
              />
            </label>
          )}
          <label className="label">
            Email
            <input
              ref={emailRef}
              type="email"
              placeholder="Email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              aria-invalid={error ? true : undefined}
              className={`field mt-2 font-normal ${error ? "border-error" : ""}`}
            />
          </label>
          <label className="label">
            Password
            <input
              type="password"
              placeholder="Password"
              autoComplete={tab === "login" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              aria-invalid={error ? true : undefined}
              className={`field mt-2 font-normal ${error ? "border-error" : ""}`}
            />
          </label>

          {error && <Banner role="alert" tone="error" title={error} />}

          <button type="submit" aria-disabled={loading} className="btn-primary w-full">
            {loading ? (tab === "login" ? "Signing in…" : "Creating account…") : tab === "login" ? "Sign In" : "Create Account"}
          </button>
        </form>
      </div>
    </main>
  );
}
