"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { hasRole, useAuth } from "../context/AuthContext";
import { Logo, MenuIcon } from "./ui";

const LINK = "whitespace-nowrap border-b-2 py-3 text-small transition-colors duration-150";
const linkClass = (current: boolean) =>
  `${LINK} ${current ? "border-butter text-chalk" : "border-transparent text-dust hover:text-chalk"}`;

export default function Navbar() {
  const { user, isAuthenticated, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const pathname = usePathname();
  const here = (href: string) => (pathname === href ? { "aria-current": "page" as const } : {});

  const links = (
    <>
      {isAuthenticated && (
        <Link href="/privacy" className={linkClass(pathname === "/privacy")} {...here("/privacy")}>
          Privacy &amp; data
        </Link>
      )}
      {hasRole(user, "instructor") && (
        <Link href="/instructor" className={linkClass(pathname === "/instructor")} {...here("/instructor")}>
          Class hotspots
        </Link>
      )}
      {hasRole(user, "researcher") && (
        <Link href="/dashboard" className={linkClass(pathname === "/dashboard")} {...here("/dashboard")}>
          Dashboard
        </Link>
      )}
    </>
  );
  const account = isAuthenticated && user && (
    <>
      <span className="text-small text-chalk">
        {user.display_name}
        {user.role !== "student" && <span className="text-dust"> ({user.role})</span>}
      </span>
      <button type="button" onClick={logout} className="min-h-[44px] px-1 text-small text-dust transition-colors hover:text-chalk">
        Logout
      </button>
    </>
  );

  return (
    <nav aria-label="Main" className="border-b border-line bg-board px-4 md:px-6">
      <div className="flex min-h-[60px] flex-wrap items-center justify-between gap-x-7">
        <div className="flex flex-wrap items-center gap-x-6">
          <Link
            href="/"
            className="flex items-center gap-2.5 whitespace-nowrap py-2 pr-3 font-head text-[20px] font-bold text-chalk"
          >
            <Logo />
            Adaptive Load Tutor
          </Link>
          <div className="hidden items-center gap-x-6 md:flex">{links}</div>
        </div>
        <div className="hidden items-center gap-4 md:flex">{account}</div>
        <button
          type="button"
          className="flex h-11 w-11 items-center justify-center text-chalk md:hidden"
          aria-expanded={open}
          aria-controls="main-menu"
          aria-label="Menu"
          onClick={() => setOpen((o) => !o)}
        >
          <MenuIcon />
        </button>
      </div>
      {open && (
        <div id="main-menu" className="flex flex-col gap-1 border-t border-line pb-3 md:hidden">
          {links}
          <div className="flex items-center justify-between">{account}</div>
        </div>
      )}
    </nav>
  );
}
