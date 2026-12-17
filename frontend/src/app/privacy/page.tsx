"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import Navbar from "../../components/Navbar";
import ConsentForm from "../../components/ConsentForm";
import { useAuth } from "../../context/AuthContext";
import { API_BASE, deleteJSON, errorMessage } from "../../lib/api";
import { useConsentState } from "../../lib/consent";
import { Banner } from "../../components/ui";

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

  const failed = message !== null && /failed/i.test(message);
  const dataRow = (title: string, body: string, button: React.ReactNode) => (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-t border-line py-4">
      <div>
        <h3 className="text-ui font-semibold text-chalk">{title}</h3>
        <p className="text-small text-dust">{body}</p>
      </div>
      {button}
    </div>
  );

  const yourData = (
    <>
      <div role="status">
        {message && <Banner tone={failed ? "error" : "correct"} title={message} />}
      </div>
      <section aria-labelledby="your-data-title">
        <h2 id="your-data-title" className="heading mb-3">
          Your data
        </h2>
        {dataRow(
          "Get a copy",
          "Everything we hold about you, as one JSON file.",
          <button type="button" onClick={download} disabled={busy} className="btn-secondary">
            Download my data
          </button>,
        )}
        {dataRow(
          "Delete study data",
          "Removes your activity and answers. Your account stays.",
          <button type="button" onClick={() => deleteData(false)} disabled={busy} className="btn-delete">
            Delete my study data
          </button>,
        )}
        {dataRow(
          "Delete everything",
          "Removes your account and all of its data. You can’t undo this.",
          <button type="button" onClick={() => deleteData(true)} disabled={busy} className="btn-delete">
            Delete my account
          </button>,
        )}
      </section>
    </>
  );

  return (
    <>
      <Navbar />
      <main id="main" tabIndex={-1} className="mx-auto max-w-[1240px] space-y-8 px-4 py-10 outline-none md:px-8">
        <div>
          <h1 className="font-head text-display font-bold text-chalk">Privacy &amp; data</h1>
          <p className="mt-2 text-body text-dust">
            Change what the study may collect, get a copy of your data, or delete it.
          </p>
        </div>
        {loading ? (
          <p className="text-dust">Loading...</p>
        ) : !isAuthenticated ? (
          <p className="text-chalk">
            <Link href="/" className="link">
              Log in
            </Link>{" "}
            to manage your choices and your data.
          </p>
        ) : state ? (
          <ConsentForm
            key={state.consent?.created_at ?? "none"}
            layout="privacy"
            initial={state.consent ?? undefined}
            submitLabel="Save my choices"
            onSaved={(s) => {
              setState(s);
              setMessage("Your choices have been saved.");
            }}
            belowChoices={yourData}
          />
        ) : (
          <p className="text-dust">Loading...</p>
        )}
      </main>
    </>
  );
}
