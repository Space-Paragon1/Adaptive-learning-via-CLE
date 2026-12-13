"use client";

import { useAuth } from "../context/AuthContext";
import AuthModal from "../components/AuthModal";
import Tutor from "../components/Tutor";
import ErrorBoundary from "../components/ErrorBoundary";

export default function Page() {
  const { isAuthenticated, loading } = useAuth();

  if (loading) {
    return <div className="min-h-screen flex items-center justify-center text-gray-400">Loading...</div>;
  }

  if (!isAuthenticated) {
    return <AuthModal />;
  }

  return (
    <ErrorBoundary>
      <Tutor />
    </ErrorBoundary>
  );
}
