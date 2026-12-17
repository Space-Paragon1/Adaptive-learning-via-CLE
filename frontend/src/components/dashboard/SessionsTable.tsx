"use client";

import { useEffect, useState } from "react";
import { getJSON } from "../../lib/api";

interface Session {
  session_id: string;
  user_email: string;
  created_at: string;
  event_count: number;
  mean_load: number | null;
  problems_attempted: number;
  problems_solved: number;
}

interface SessionsTableProps {
  onSelectSession: (sessionId: string) => void;
  selectedSessionId?: string | null;
}

export default function SessionsTable({
  onSelectSession,
  selectedSessionId,
}: SessionsTableProps) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getJSON("/analytics/sessions")
      .then((data: Session[]) => {
        setSessions(data);
        setLoading(false);
      })
      .catch((err) => {
        setError(err.message);
        setLoading(false);
      });
  }, []);

  if (loading) return <p className="py-6 text-dust">Loading sessions...</p>;
  if (error) return <p className="py-6 text-error">Could not load sessions: {error}</p>;
  if (sessions.length === 0) return <p className="py-6 text-dust">No sessions yet. They appear here once learners start the tutor.</p>;

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-small">
        <caption className="sr-only">Sessions. Choose a row to see its load over time.</caption>
        <thead className="border-b border-edge text-dust">
          <tr>
            <th scope="col" className="py-2 pr-3 font-medium">Session ID</th>
            <th scope="col" className="py-2 pr-3 font-medium">User</th>
            <th scope="col" className="py-2 pr-3 font-medium">Start Time</th>
            <th scope="col" className="py-2 pr-3 font-medium">Events</th>
            <th scope="col" className="py-2 pr-3 font-medium">Problems Attempted</th>
            <th scope="col" className="py-2 font-medium">Problems Solved</th>
          </tr>
        </thead>
        <tbody>
          {sessions.map((s) => {
            const isSelected = s.session_id === selectedSessionId;
            return (
              <tr
                key={s.session_id}
                onClick={() => onSelectSession(s.session_id)}
                className={`cursor-pointer border-b border-line transition-colors duration-150 ${
                  isSelected ? "bg-ledge text-chalk" : "text-chalk hover:bg-ledge/50"
                }`}
              >
                <td className="py-3 pr-3 font-mono font-medium">
                  {/* A real button, so keyboard users can pick a session too. */}
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onSelectSession(s.session_id);
                    }}
                    aria-pressed={isSelected}
                    aria-label={`Show load timeline for session ${s.session_id.slice(0, 8)}`}
                    className="rounded-tag font-mono hover:underline"
                  >
                    {s.session_id.slice(0, 8)}
                  </button>
                </td>
                <td className="break-all py-3 pr-3">{s.user_email}</td>
                <td className="whitespace-nowrap py-3 pr-3">{new Date(s.created_at).toLocaleString()}</td>
                <td className="py-3 pr-3">{s.event_count}</td>
                <td className="py-3 pr-3">{s.problems_attempted}</td>
                <td className="py-3">{s.problems_solved}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
