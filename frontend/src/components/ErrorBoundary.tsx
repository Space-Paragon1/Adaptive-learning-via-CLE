"use client";

import { Component, ErrorInfo, ReactNode } from "react";
import { reportError } from "../lib/monitoring";

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  hasError: boolean;
  message: string;
}

export default class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    reportError(error, { boundary: "app", component_stack: (info.componentStack ?? "").slice(0, 500) });
  }

  render() {
    if (this.state.hasError) {
      return (
        this.props.fallback ?? (
          <main className="mx-auto flex min-h-[70vh] max-w-xl flex-col justify-center px-6 py-16">
            <div role="alert" className="panel border-error p-8">
              <h2 className="heading mb-3 text-error">Something went wrong</h2>
              <p className="mb-2 text-dust">
                The tutor could not reach the server. Your submitted work is saved. Reload the page to try again.
              </p>
              {this.state.message && <p className="mb-6 font-mono text-small text-dust">{this.state.message}</p>}
              {!this.state.message && <div className="mb-4" />}
              <button type="button" onClick={() => window.location.reload()} className="btn btn-primary">
                Reload
              </button>
            </div>
          </main>
        )
      );
    }
    return this.props.children;
  }
}
