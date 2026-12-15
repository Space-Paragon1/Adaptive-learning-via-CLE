"use client";

import { useState } from "react";
import { useAuth } from "../context/AuthContext";
import { errorMessage } from "../lib/api";

export default function AuthModal() {
  const { login, register } = useAuth();
  const [tab, setTab] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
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

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="auth-title"
        className="bg-slate-800 rounded-xl p-8 w-full max-w-md shadow-2xl border border-slate-700"
      >
        <h2 id="auth-title" className="text-2xl font-bold text-center mb-6 text-white">Adaptive Load Tutor</h2>

        <div className="flex mb-6 bg-slate-900 rounded-lg p-1" role="group" aria-label="Account">
          <button
            type="button"
            aria-pressed={tab === "login"}
            onClick={() => setTab("login")}
            className={`flex-1 py-2 rounded-md text-sm font-medium transition ${
              tab === "login" ? "bg-blue-600 text-white" : "text-gray-400 hover:text-white"
            }`}
          >
            Login
          </button>
          <button
            type="button"
            aria-pressed={tab === "register"}
            onClick={() => setTab("register")}
            className={`flex-1 py-2 rounded-md text-sm font-medium transition ${
              tab === "register" ? "bg-blue-600 text-white" : "text-gray-400 hover:text-white"
            }`}
          >
            Register
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4" aria-busy={loading}>
          {tab === "register" && (
            <label className="block text-sm text-gray-300">
              Display name
              <input
                type="text"
                placeholder="Display Name"
                autoComplete="nickname"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                required
                className="mt-1 w-full px-4 py-2.5 bg-slate-900 border border-slate-600 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-blue-500"
              />
            </label>
          )}
          <label className="block text-sm text-gray-300">
            Email
            <input
              type="email"
              placeholder="Email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              className="mt-1 w-full px-4 py-2.5 bg-slate-900 border border-slate-600 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-blue-500"
            />
          </label>
          <label className="block text-sm text-gray-300">
            Password
            <input
              type="password"
              placeholder="Password"
              autoComplete={tab === "login" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              className="mt-1 w-full px-4 py-2.5 bg-slate-900 border border-slate-600 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-blue-500"
            />
          </label>

          {error && <div role="alert" className="text-red-400 text-sm">{error}</div>}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded-lg font-medium transition"
          >
            {loading ? (tab === "login" ? "Signing in…" : "Creating account…") : tab === "login" ? "Sign In" : "Create Account"}
          </button>
        </form>
      </div>
    </div>
  );
}
