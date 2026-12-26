"use client";

// Shared Chalkboard pieces: the tick arc, icons and banners.
// See docs/design/chalkboard/HANDOFF.md and GuideGauge / GuideComponents in that folder.

import { useEffect, useRef, type ReactNode } from "react";

export const TICKS = 31;

/** Whether tick ``i`` (0..30) is lit for a score out of 100. */
export function tickLit(i: number, score100: number): boolean {
  return (i / (TICKS - 1)) * 100 <= score100;
}

/**
 * A half circle of 31 ticks, left to right. Lit ticks use ``color``; the rest use ``track``.
 * ``score100`` null means nothing is lit (still collecting data).
 */
export function TickArc({
  score100,
  color,
  track = "#4A6A5C",
  size = 240,
  strokeWidth = 5,
  className = "",
}: {
  score100: number | null;
  color: string;
  track?: string;
  size?: number;
  strokeWidth?: number;
  className?: string;
}) {
  const cx = 100;
  const cy = 100;
  const outer = 92;
  const inner = 76;
  return (
    <svg
      viewBox="0 0 200 106"
      width={size}
      height={(size * 106) / 200}
      aria-hidden="true"
      focusable="false"
      className={className}
    >
      {Array.from({ length: TICKS }, (_, i) => {
        const a = Math.PI - (i / (TICKS - 1)) * Math.PI;
        const cos = Math.cos(a);
        const sin = Math.sin(a);
        const lit = score100 !== null && tickLit(i, score100);
        return (
          <line
            key={i}
            x1={cx + inner * cos}
            y1={cy - inner * sin}
            x2={cx + outer * cos}
            y2={cy - outer * sin}
            stroke={lit ? color : track}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            style={{ transition: "stroke 0.6s ease" }}
          />
        );
      })}
    </svg>
  );
}

const icon = (path: ReactNode, size = 18) =>
  function Icon({ className = "" }: { className?: string }) {
    return (
      <svg
        aria-hidden="true"
        focusable="false"
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
        className={`shrink-0 ${className}`}
      >
        {path}
      </svg>
    );
  };

export const CheckIcon = icon(<path d="M5 12.5l4.5 4.5L19 7.5" />);
export const CrossIcon = icon(<path d="M6 6l12 12M18 6L6 18" />);
export const DownloadIcon = icon(<path d="M12 4v11M7 10.5l5 5 5-5M5 20h14" />, 16);
export const WarningIcon = icon(
  <>
    <path d="M12 3.5L2.5 20h19z" />
    <path d="M12 10v4.5M12 17.5v.01" />
  </>,
);
export const InfoIcon = icon(
  <>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 11v5.5M12 7.5v.01" />
  </>,
);
export const BulbIcon = icon(
  <>
    <path d="M9 18h6M10 21h4" />
    <path d="M12 3a6 6 0 00-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0012 3z" />
  </>,
  22,
);
export const ChevronIcon = icon(<path d="M9 6l6 6-6 6" />, 16);
export const ChevronDownIcon = icon(<path d="M6 9l6 6 6-6" />, 16);
export const CameraOffIcon = icon(
  <>
    <path d="M3 3l18 18" />
    <path d="M10.5 6H15a1 1 0 011 1v3l5-3v10l-3.5-2.1M16 16v1a1 1 0 01-1 1H4a1 1 0 01-1-1V7a1 1 0 011-1h1" />
  </>,
);
export const CameraIcon = icon(
  <>
    <rect x="3" y="6" width="13" height="12" rx="1" />
    <path d="M16 10l5-3v10l-5-3" />
  </>,
);
export const ClockIcon = icon(
  <>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7v5l3 2" />
  </>,
);
export const MenuIcon = icon(<path d="M4 7h16M4 12h16M4 17h16" />, 22);
export const GripIcon = icon(
  <>
    <circle cx="9" cy="6" r="1" fill="currentColor" />
    <circle cx="15" cy="6" r="1" fill="currentColor" />
    <circle cx="9" cy="12" r="1" fill="currentColor" />
    <circle cx="15" cy="12" r="1" fill="currentColor" />
    <circle cx="9" cy="18" r="1" fill="currentColor" />
    <circle cx="15" cy="18" r="1" fill="currentColor" />
  </>,
  16,
);

/** The product mark: a few chalk strokes of the gauge. */
export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      width={size}
      height={size}
      viewBox="0 0 28 28"
      fill="none"
      stroke="#F3D67C"
      strokeWidth="2.5"
      strokeLinecap="round"
    >
      <path d="M4 19l3.5-1M7 10.5l3 2.5M14 6v4M21 10.5l-3 2.5" />
      <path d="M24 19l-3.5-1" stroke="#7C9788" />
    </svg>
  );
}

type Tone = "correct" | "wrong" | "error" | "info";

const TONE: Record<Tone, { box: string; text: string; Icon: (p: { className?: string }) => JSX.Element }> = {
  correct: { box: "bg-correct-bg", text: "text-correct", Icon: CheckIcon },
  wrong: { box: "bg-wrong-bg", text: "text-wrong", Icon: CrossIcon },
  error: { box: "bg-error-bg", text: "text-error", Icon: WarningIcon },
  info: { box: "", text: "text-chalk", Icon: InfoIcon },
};

/** A result banner: an icon, a word and a colour, so the meaning never rests on colour alone. */
export function Banner({
  tone,
  title,
  children,
  action,
  className = "",
  ...rest
}: {
  tone: Tone;
  title: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
  className?: string;
} & Omit<React.HTMLAttributes<HTMLDivElement>, "title">) {
  const t = TONE[tone];
  return (
    <div className={`flex items-start gap-3 rounded-inset px-4 py-3 ${t.box} ${className}`} {...rest}>
      <t.Icon className={`mt-0.5 ${t.text}`} />
      <div className="min-w-0 flex-1">
        <div className={`text-ui ${t.text}`}>{title}</div>
        {children}
      </div>
      {action}
    </div>
  );
}

/** A full-page message (loading, errors) in the page's own style. */
export function PageMessage({ children }: { children: ReactNode }) {
  return <div className="flex min-h-screen items-center justify-center px-4 text-center text-dust">{children}</div>;
}

// Whether the learner has clicked or pressed a key since the page loaded.
let interacted = false;
if (typeof window !== "undefined") {
  const mark = () => {
    interacted = true;
  };
  window.addEventListener("pointerdown", mark, { capture: true, once: true });
  window.addEventListener("keydown", mark, { capture: true, once: true });
}

/**
 * Focus this element when it first appears after something the learner did: a new screen
 * (consent, a quiz, the tutor) moves the screen-reader cursor to its heading instead of
 * leaving it on the page body. On a fresh page load focus stays put, so the first Tab is
 * still "Skip to main content". It also never takes focus from a control the learner is on.
 * The element needs tabIndex={-1}.
 */
export function useFocusOnMount<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  useEffect(() => {
    const active = document.activeElement;
    if (interacted && (!active || active === document.body)) ref.current?.focus({ preventScroll: true });
  }, []);
  return ref;
}

/** A screen's main heading; it takes focus when the screen appears (see useFocusOnMount). */
export function ScreenTitle({ children, className = "" }: { children: ReactNode; className?: string }) {
  const ref = useFocusOnMount<HTMLHeadingElement>();
  return (
    <h1 ref={ref} tabIndex={-1} className={`font-head text-display font-bold text-chalk outline-none ${className}`}>
      {children}
    </h1>
  );
}
