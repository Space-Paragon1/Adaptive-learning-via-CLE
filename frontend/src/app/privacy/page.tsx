"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import Navbar from "../../components/Navbar";
import ConsentForm from "../../components/ConsentForm";
import { useAuth } from "../../context/AuthContext";
import { API_BASE, deleteJSON, errorMessage } from "../../lib/api";
import { useConsentState } from "../../lib/consent";

export default function PrivacyPage() {
  const { isAuthenticated, loading, logout } = useAuth();
  const { state, setState } = useConsentState(isAuthenticated);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();

  async function download() {
    setBusy(true);
    try {
      const res = await fetch(`${API_BASE}/me/data`, { credentials: "include" });
      if (!res.ok) throw new Error(await res.text());
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = "adaptive-load-tutor-my-data.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setMessage(`Download failed: ${errorMessage(e)}`);
    } finally {
      setBusy(false);
    }
  }

  async function deleteData(includeAccount: boolean) {
    const question = includeAccount
      ? "Delete your account and all of your study data? This cannot be undone."
      : "Delete all of your study data (sessions, telemetry, webcam features, ratings and submissions)? Your account stays. This cannot be undone.";
    if (!window.confirm(question)) return;
    setBusy(true);
    try {
      await deleteJSON(`/me/data${includeAccount ? "?include_account=true" : ""}`);
      if (includeAccount) {
        await logout().catch(() => {});
        router.push("/");
        return;
      }
      setMessage("Your study data has been deleted.");
    } catch (e) {
      setMessage(`Deletion failed: ${errorMessage(e)}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Navbar />
      <main id="main" tabIndex={-1} className="outline-none max-w-2xl mx-auto px-4 py-10 space-y-10">
        {loading ? (
          <p className="text-gray-400">Loading...</p>
        ) : !isAuthenticated ? (
          <p className="text-gray-300">
            <Link href="/" className="text-blue-400 hover:underline">Log in</Link> to manage your choices and your data.
          </p>
        ) : (
          <>
            <section>
              {state ? (
                <ConsentForm
                  key={state.consent?.created_at ?? "none"}
                  initial={state.consent ?? undefined}
                  submitLabel="Save my choices"
                  onSaved={(s) => {
                    setState(s);
                    setMessage("Your choices have been saved.");
                  }}
                />
              ) : (
                <p className="text-gray-400">Loading...</p>
              )}
            </section>

            {message && (
              <p className="text-sm text-blue-300" role="status">
                {message}
              </p>
            )}

            <section className="space-y-3">
              <h2 className="text-xl font-semibold text-white">Your data</h2>
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={download}
                  disabled={busy}
                  className="px-4 py-2 bg-slate-700 hover:bg-slate-600 disabled:opacity-50 text-white rounded-lg text-sm"
                >
                  Download my data
                </button>
                <button
                  type="button"
                  onClick={() => deleteData(false)}
                  disabled={busy}
                  className="px-4 py-2 bg-red-900 hover:bg-red-800 disabled:opacity-50 text-white rounded-lg text-sm"
                >
                  Delete my study data
                </button>
                <button
                  type="button"
                  onClick={() => deleteData(true)}
                  disabled={busy}
                  className="px-4 py-2 bg-red-700 hover:bg-red-600 disabled:opacity-50 text-white rounded-lg text-sm"
                >
                  Delete my account
                </button>
              </div>
            </section>
          </>
        )}
      </main>
    </>
  );
}
