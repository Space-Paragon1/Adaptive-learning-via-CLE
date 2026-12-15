"use client";

import { createContext, useCallback, useContext, useEffect, useState, ReactNode } from "react";
import { getJSON, postJSON } from "../lib/api";

export type Role = "student" | "instructor" | "researcher" | "admin";

export interface User {
  id: string;
  email: string;
  display_name: string;
  role: Role;
}

interface AuthContextType {
  user: User | null;
  /** True until the first /auth/me check finishes. */
  loading: boolean;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, displayName: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType>({
  user: null,
  loading: true,
  isAuthenticated: false,
  login: async () => {},
  register: async () => {},
  logout: async () => {},
});

const RANK: Record<Role, number> = { student: 0, instructor: 1, researcher: 2, admin: 3 };

export function hasRole(user: User | null, role: Role): boolean {
  return !!user && (RANK[user.role] ?? -1) >= RANK[role];
}

export function useAuth() {
  return useContext(AuthContext);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchMe = useCallback(async () => {
    try {
      setUser(await getJSON("/auth/me"));
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  // The session lives in an httpOnly cookie; ask the API who we are.
  useEffect(() => {
    let cancelled = false;
    getJSON("/auth/me")
      .then((u: User) => {
        if (!cancelled) setUser(u);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function login(email: string, password: string) {
    await postJSON("/auth/login", { email, password });
    await fetchMe();
  }

  async function register(email: string, password: string, displayName: string) {
    await postJSON("/auth/register", { email, password, display_name: displayName });
    await fetchMe();
  }

  async function logout() {
    try {
      await postJSON("/auth/logout", {});
    } finally {
      setUser(null);
    }
  }

  return (
    <AuthContext.Provider value={{ user, loading, isAuthenticated: !!user, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
