"use client";

import { useAuth } from "../context/AuthContext";
import AuthModal from "../components/AuthModal";
import ConsentForm from "../components/ConsentForm";
import Navbar from "../components/Navbar";
import Tutor from "../components/Tutor";
import StudyBanner from "../components/StudyBanner";
import StudyFlow from "../components/StudyFlow";
import ErrorBoundary from "../components/ErrorBoundary";
import { useConsentState } from "../lib/consent";
import { useStudyState } from "../lib/study";

function Centered({ children }: { children: React.ReactNode }) {
  return <div className="min-h-screen flex items-center justify-center text-gray-400">{children}</div>;
}

export default function Page() {
  const { isAuthenticated, loading } = useAuth();
  const { state, error, setState } = useConsentState(isAuthenticated);
  const consented = Boolean(state && !state.needs_consent);
  const study = useStudyState(isAuthenticated && consented);

  if (loading) return <Centered>Loading...</Centered>;
  if (!isAuthenticated) return <AuthModal />;
  if (error) return <Centered>Could not load your consent settings: {error}</Centered>;
  if (!state) return <Centered>Loading...</Centered>;

  if (state.needs_consent) {
    const declined = state.consent !== null && !state.consent.participate &&
      state.consent.consent_version === state.current_version;
    return (
      <>
        <Navbar />
        <main id="main" tabIndex={-1} className="outline-none max-w-2xl mx-auto px-4 py-10">
          {declined ? (
            <div className="space-y-3">
              <h1 className="text-2xl font-bold text-white">You chose not to take part</h1>
              <p className="text-gray-300">
                Nothing about your activity is recorded. If you change your mind, you can review the study
                information again below. To remove your account, go to Privacy &amp; data.
              </p>
            </div>
          ) : null}
          <div className={declined ? "mt-8" : ""}>
            <ConsentForm submitLabel="I agree" onSaved={setState} />
          </div>
        </main>
      </>
    );
  }

  if (study.error) return <Centered>Could not load your study progress: {study.error}</Centered>;
  if (!study.state) return <Centered>Loading...</Centered>;

  // In a study, every step except the learning phase replaces the tutor.
  if (study.state.enabled && study.state.stage !== "learning") {
    return (
      <>
        <Navbar />
        <main id="main" tabIndex={-1} className="outline-none max-w-3xl mx-auto px-4 py-10">
          <StudyFlow state={study.state} onChange={study.setState} />
        </main>
      </>
    );
  }

  const consent = state.consent!;
  return (
    <ErrorBoundary>
      <Tutor
        consent={{ telemetry: consent.telemetry, webcam: consent.webcam }}
        banner={
          study.state.enabled ? (
            <StudyBanner state={study.state} fetchedAt={study.fetchedAt} onChange={study.setState} />
          ) : null
        }
      />
    </ErrorBoundary>
  );
}
