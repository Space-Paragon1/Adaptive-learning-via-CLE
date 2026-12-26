"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { postJSON, getJSON, errorMessage } from "../lib/api";
import { runTestsInWorker, type RunResult } from "../lib/browserRunner";
import { preloadPython, runPythonTests } from "../lib/pythonRunner";
import LanguagePicker, { loadLanguage, saveLanguage } from "./LanguagePicker";
import { Telemetry } from "./Telemetry";
import { EVENT_SCHEMA_VERSION, type EventName, type EventPayloads, type KeystrokeSummary } from "../lib/eventSchema";
import { ActivityTracker, RereadTracker, editDistance, errorTypeOf } from "../lib/telemetrySignals";
import WebcamPanel, { loadWebcamMode, saveWebcamMode, type DeviceInfo, type WebcamMode } from "./WebcamPanel";
import { OnDeviceEngine, emptyStore, forgetStore, loadStore, saveStore, type Features } from "../lib/onDevice";
import CodeEditor from "./CodeEditor";
import LoadGauge, { addTrendPoint, type LoadPoint } from "./LoadGauge";
import { Banner, BulbIcon, ClockIcon, PageMessage, useFocusOnMount } from "./ui";
import HintPanel from "./HintPanel";
import AiTutorPanel from "./AiTutorPanel";
import ProblemDescription from "./ProblemDescription";
import ProblemSidebar from "./ProblemSidebar";
import Navbar from "./Navbar";
import EffortProbe, { QUESTION as PROBE_QUESTION } from "./EffortProbe";
import WorkedExample from "./WorkedExample";
import ParsonsBoard from "./ParsonsBoard";
import { ITEM_TYPE_LABELS, assembleParsons, isStudyOnly } from "../lib/itemTypes";
import { shouldAsk, suggestionFor, type PolicyTrigger } from "../lib/policyMoves";
import { ProbeScheduler, type ProbeTrigger } from "../lib/experienceSampling";
import { formatRemaining, msUntil } from "../lib/study";
import type {
  ItemType,
  ItemView,
  Language,
  ParsonsLine,
  PolicyDecision,
  Problem,
  ProblemListItem,
  LoadEstimate,
  SubmissionResult,
  WebcamFeature,
} from "../lib/types";
import { useAuth } from "../context/AuthContext";

/** The device clock (a plain function, so event handlers can call it). */
const nowMs = () => Date.now();

export interface TutorConsent {
  telemetry: boolean;
  webcam: boolean;
}

/** `banner` is shown under the navigation bar (the study's learning-phase banner). */
export default function Tutor({ consent, banner }: { consent: TutorConsent; banner?: React.ReactNode }) {
  const { isAuthenticated, user } = useAuth();
  // Tutor only renders client-side after login, so window.crypto is available.
  const [sessionId] = useState<string>(() => window.crypto.randomUUID());
  const [consentWebcam, setConsentWebcam] = useState(false);
  const webcamBuf = useRef<WebcamFeature[]>([]);
  // Arriving at the tutor (after consent or the pre-test) puts the screen-reader cursor in the work area.
  const mainRef = useFocusOnMount<HTMLElement>();
  const rateRef = useRef<HTMLButtonElement>(null);
  const [probeNote, setProbeNote] = useState("");
  // Where the camera's features go: kept in this browser (lib/onDevice.ts) or sent to the study.
  const [webcamMode, setWebcamMode] = useState<WebcamMode>(() => loadWebcamMode(consent.webcam));
  const shareWebcam = consentWebcam && consent.webcam && webcamMode === "study";
  const onDevice = consentWebcam && !shareWebcam;
  const onDeviceRef = useRef(false);
  useEffect(() => {
    onDeviceRef.current = onDevice;
  }, [onDevice]);
  const userId = user?.id ?? "anonymous";
  const [engine] = useState(() => new OnDeviceEngine(loadStore(userId)));
  const deviceInfoOf = (e: OnDeviceEngine): DeviceInfo => ({
    baseline: e.store.baseline.length, ratings: e.pairs.length, share: e.store.share,
  });
  const [deviceInfo, setDeviceInfo] = useState<DeviceInfo>(() => deviceInfoOf(engine));
  const lastActivityRef = useRef(0);
  const [load, setLoad] = useState<LoadEstimate | null>(null);
  // The last 10 minutes of load readings, for the gauge's trend line (one point a minute).
  const [loadHistory, setLoadHistory] = useState<LoadPoint[]>([]);

  // Problem state
  const [problems, setProblems] = useState<ProblemListItem[]>([]);
  // The language the learner practises; problems are listed and chosen in it.
  // Tutor renders only on the client (after auth), so the saved choice can be read at once.
  const [language, setLanguage] = useState<Language>(() =>
    typeof window === "undefined" ? "javascript" : loadLanguage(),
  );
  useEffect(() => {
    if (language === "python") void preloadPython();
  }, [language]);
  const [currentProblem, setCurrentProblem] = useState<Problem | null>(null);
  const [code, setCode] = useState("");
  const [solvedIds, setSolvedIds] = useState<Set<string>>(new Set());
  const [submitting, setSubmitting] = useState(false);
  const [lastResult, setLastResult] = useState<SubmissionResult | null>(null);
  // Submit could not reach the grader (network or server): not the learner's mistake.
  const [submitFailed, setSubmitFailed] = useState(false);
  const [localRun, setLocalRun] = useState<RunResult | null>(null);
  const [runningLocal, setRunningLocal] = useState(false);

  // How the current problem is presented (worked example, Parsons...; lib/itemTypes.ts).
  const [itemType, setItemType] = useState<ItemType>("full");
  const [itemView, setItemView] = useState<ItemView | null>(null);
  const [parsonsLines, setParsonsLines] = useState<ParsonsLine[]>([]);

  // The policy's suggested move (app/policy.py), shown until the learner answers it.
  const [suggestion, setSuggestion] = useState<PolicyDecision | null>(null);
  const suggestionRef = useRef<PolicyDecision | null>(null);
  const lastLoadAskRef = useRef<number | null>(null);
  // Hints opened for the learner by the policy (HintPanel shows at least this many).
  const [hintFloor, setHintFloor] = useState(0);
  const requestMoveRef = useRef<(t: PolicyTrigger) => void>(() => {});

  // When the current problem was fetched (device clock), to count down an anchor trial's cap.
  const [problemFetchedAt, setProblemFetchedAt] = useState(() => Date.now());
  const [clockNow, setClockNow] = useState(() => Date.now());
  useEffect(() => {
    if (currentProblem?.move_on_at_ms == null) return;
    const t = setInterval(() => setClockNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [currentProblem?.move_on_at_ms]);
  const moveOnIn =
    currentProblem?.move_on_at_ms != null && currentProblem.server_now_ms != null
      ? msUntil(currentProblem.move_on_at_ms, currentProblem.server_now_ms, problemFetchedAt, clockNow)
      : null;

  // Experience sampling (lib/experienceSampling.ts): one prompt at a time.
  const schedulerRef = useRef<ProbeScheduler | null>(null);
  const [probe, setProbe] = useState<
    { trigger: ProbeTrigger; promptedAt: number; windowMs: number; problemId: string | null } | null
  >(null);

  // Load persisted solved problems for authenticated users
  useEffect(() => {
    if (!isAuthenticated) return;
    getJSON("/auth/me/solved")
      .then((ids: string[]) => setSolvedIds(new Set(ids)))
      .catch(() => {});
  }, [isAuthenticated]);

  const telemetry = useMemo(() => {
    // Without telemetry consent nothing is logged or sent.
    return sessionId && consent.telemetry ? new Telemetry(sessionId) : null;
  }, [sessionId, consent.telemetry]);

  // Create the session on the backend (and update its consent flags). Every
  // session-scoped call waits for this: the API rejects unknown sessions.
  const [sessionReady, setSessionReady] = useState(false);
  const [showLoad, setShowLoad] = useState(false);
  const [aiTutor, setAiTutor] = useState(false);
  useEffect(() => {
    if (!sessionId) return;
    postJSON("/sessions", {
      session_id: sessionId,
      consent_telemetry: consent.telemetry,
      consent_webcam: shareWebcam,
      // The server then refuses any webcam upload for this session.
      webcam_on_device: onDevice,
    })
      .then((s: { show_load?: boolean; ai_tutor?: boolean }) => {
        // The study arm decides whether the learner sees their load estimate,
        // and whether they get the LLM tutor.
        setShowLoad(s.show_load !== false);
        setAiTutor(s.ai_tutor === true);
        setSessionReady(true);
      })
      .catch(() => {});
  }, [sessionId, shareWebcam, onDevice, consent.telemetry]);

  // Start telemetry batching
  useEffect(() => {
    if (!telemetry || !sessionReady) return;
    telemetry.start(async (batch) => {
      // sent_at_ms lets the server correct this device's clock skew.
      await postJSON("/events/batch", {
        session_id: sessionId,
        schema_version: EVENT_SCHEMA_VERSION,
        events: batch,
        sent_at_ms: Date.now(),
      });
    });
    telemetry.log("session_start", { consent_webcam: shareWebcam });
    return () => telemetry.stop();
  }, [telemetry, sessionId, sessionReady, shareWebcam]);

  // Flush webcam features every 3s
  useEffect(() => {
    if (!sessionId) return;
    const t = setInterval(async () => {
      if (!shareWebcam || webcamBuf.current.length === 0) return;
      const features = webcamBuf.current.splice(0, 20);
      try {
        await postJSON("/webcam/batch", { session_id: sessionId, features, sent_at_ms: Date.now() });
      } catch {
        webcamBuf.current.unshift(...features);
      }
    }, 3000);
    return () => clearInterval(t);
  }, [sessionId, shareWebcam]);

  // On-device mode: fetch the load model (as JSON) and the shared calibration once.
  const [modelLoaded, setModelLoaded] = useState(false);
  useEffect(() => {
    if (!onDevice || modelLoaded) return;
    getJSON("/on-device/model")
      .then(async (m: { version: string; model: OnDeviceEngine["model"] }) => {
        engine.model = m.model;
        engine.modelVersion = m.version;
        engine.shared = await getJSON(`/on-device/calibration?model_version=${encodeURIComponent(m.version)}`);
        setModelLoaded(true);
        setDeviceInfo(deviceInfoOf(engine));
      })
      .catch(() => {});
  }, [onDevice, modelLoaded, engine]);

  // On-device mode: learn the learner's usual look in their first active minutes with the camera on.
  useEffect(() => {
    if (!onDevice) return;
    const t = setInterval(() => {
      const now = Date.now();
      if (now - lastActivityRef.current < 10_000 && engine.sampleBaseline(now)) {
        saveStore(userId, engine.store);
        setDeviceInfo(deviceInfoOf(engine));
      }
    }, 10_000);
    return () => clearInterval(t);
  }, [onDevice, engine, userId]);

  // Poll load estimate every 3s
  useEffect(() => {
    if (!sessionReady) return;
    const t = setInterval(async () => {
      try {
        // Window ends at server time. On-device mode asks for the features too and adds the camera here.
        const local = onDeviceRef.current;
        const data = await getJSON(`/load/${sessionId}${local ? "?include_features=true" : ""}`);
        const next: LoadEstimate | null =
          local && data?.features ? engine.toLoad(engine.estimate(data.features as Features, Date.now())) : data;
        setLoad(next);
        if (next && typeof next.load_score === "number") {
          setLoadHistory((h) => addTrendPoint(h, next.load_score, Date.now()));
        }
        // Policy moves use the server's estimate, so nothing derived from the camera is sent.
        if (data?.label === "HIGH") requestMoveRef.current("high_load");
      } catch {}
    }, 3000);
    return () => clearInterval(t);
  }, [sessionId, sessionReady, engine]);

  // Fetch problems list
  useEffect(() => {
    getJSON(`/problems?language=${language}`).then(setProblems).catch(() => {});
  }, [language]);

  // Fetch first/next problem (again when the learner switches language)
  useEffect(() => {
    if (!sessionReady) return;
    getJSON(`/problems/next/${sessionId}?language=${language}`)
      .then((p: Problem) => {
        setProblemFetchedAt(Date.now());
        setCurrentProblem(p);
        setCode(p.starter_code);
        setLastResult(null);
        setSubmitFailed(false);
        setLocalRun(null);
      })
      .catch(() => {});
  }, [sessionId, sessionReady, language]);

  const tlog = useCallback(
    <N extends EventName>(name: N, payload: EventPayloads[N]) => telemetry?.log(name, payload),
    [telemetry]
  );

  // Per-problem telemetry state: when it was shown, whether the first
  // keystroke was logged, and the code at the last run.
  const problemRef = useRef<{
    id: string;
    shownAt: number;
    typed: boolean;
    lastRunCode: string | null;
    starter: string;
    lastSnapshot: string;
  } | null>(null);
  const codeRef = useRef(code);
  const rereadRef = useRef<RereadTracker | null>(null);
  useEffect(() => {
    rereadRef.current = new RereadTracker((via, dwell_ms) => {
      const p = problemRef.current;
      if (p) tlog("problem_reread", { problem_id: p.id, via, dwell_ms });
    });
  }, [tlog]);
  useEffect(() => {
    if (!currentProblem) return;
    problemRef.current = {
      id: currentProblem.id,
      shownAt: Date.now(),
      typed: false,
      lastRunCode: null,
      starter: currentProblem.starter_code,
      lastSnapshot: currentProblem.starter_code,
    };
    rereadRef.current?.reset();
    tlog("problem_start", { problem_id: currentProblem.id, difficulty: currentProblem.difficulty });
  }, [currentProblem, tlog]);

  const openProbe = useCallback((trigger: ProbeTrigger) => {
    const scheduler = schedulerRef.current;
    if (!scheduler) return;
    const now = Date.now();
    setProbe((open) =>
      open ?? { trigger, promptedAt: now, windowMs: scheduler.prompted(now), problemId: problemRef.current?.id ?? null }
    );
  }, []);

  // The periodic prompt: checked every few seconds once the session exists.
  useEffect(() => {
    if (!sessionReady) return;
    schedulerRef.current = new ProbeScheduler(Date.now());
    const t = setInterval(() => {
      if (schedulerRef.current?.dueTimer(Date.now())) openProbe("timer");
    }, 5000);
    return () => clearInterval(t);
  }, [sessionReady, openProbe]);

  async function answerProbe(rating: number | null, hadFocus = false) {
    const p = probe;
    setProbe(null);
    if (!p) return;
    setProbeNote(rating === null ? "Effort check closed." : "Effort rating saved.");
    // The prompt is gone: put focus back near where the learner can rate again.
    if (hadFocus) rateRef.current?.focus();
    const now = Date.now();
    try {
      await postJSON("/labels/paas", {
        session_id: sessionId,
        prompted_at_ms: p.promptedAt,
        rating_1_9: rating,
        trigger: p.trigger,
        window_ms: p.windowMs,
        problem_id: p.problemId,
        response_ms: now - p.promptedAt,
        sent_at_ms: now,
      });
    } catch {
      // A lost rating is not worth interrupting the learner for.
    }
    // On-device mode: the rating also personalizes the estimate here.
    if (onDeviceRef.current && rating !== null && engine.addRating(p.promptedAt, p.windowMs, rating)) {
      saveStore(userId, engine.store);
      setDeviceInfo(deviceInfoOf(engine));
      const update = engine.shareable();
      if (update) postJSON("/on-device/calibration", update).catch(() => {});
    }
  }

  function setDeviceShare(share: boolean) {
    engine.setShare(share);
    saveStore(userId, engine.store);
    setDeviceInfo(deviceInfoOf(engine));
  }

  function forgetDevice() {
    forgetStore(userId);
    engine.reset(emptyStore());
    setDeviceInfo(deviceInfoOf(engine));
  }

  function handleCodeChange(next: string) {
    schedulerRef.current?.activity(Date.now());
    lastActivityRef.current = Date.now();
    setCode(next);
    codeRef.current = next;
    const p = problemRef.current;
    if (p && !p.typed) {
      p.typed = true;
      rereadRef.current?.start();
      tlog("first_keystroke", { problem_id: p.id, latency_ms: Date.now() - p.shownAt });
    }
  }

  // Edit-distance trajectory: how much the code changed, and how far it is
  // from the starter code, every 10 s while it changes. Only numbers are sent.
  useEffect(() => {
    if (!telemetry) return;
    const t = setInterval(() => {
      const p = problemRef.current;
      const current = codeRef.current;
      if (!p || !p.typed || current === p.lastSnapshot) return;
      telemetry.log("edit_progress", {
        problem_id: p.id,
        code_len: current.length,
        edit_distance_from_last: editDistance(p.lastSnapshot, current),
        edit_distance_from_start: editDistance(p.starter, current),
      });
      p.lastSnapshot = current;
    }, 10_000);
    return () => clearInterval(t);
  }, [telemetry]);

  // Scrolling back to the problem text.
  const descriptionRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = descriptionRef.current;
    if (!el || !telemetry || typeof IntersectionObserver === "undefined") return;
    const obs = new IntersectionObserver(
      (entries) => entries.forEach((e) => rereadRef.current?.visibility(e.intersectionRatio)),
      { threshold: [0, 0.2, 0.5, 1] },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [telemetry]);

  /** Whether the code changed since the last run of this problem (undefined on the first run). */
  function noteRun(current: string): boolean | undefined {
    const p = problemRef.current;
    if (!p) return undefined;
    const changed = p.lastRunCode === null ? undefined : p.lastRunCode !== current;
    p.lastRunCode = current;
    return changed;
  }

  // Idle time and tab switches.
  useEffect(() => {
    if (!telemetry) return;
    const tracker = new ActivityTracker(Date.now(), {
      idle: (duration_ms) => telemetry.log("idle", { duration_ms }),
      visibility: (state, hidden_ms) => telemetry.log("visibility_change", { state, hidden_ms }),
    });
    const onActivity = () => tracker.activity(Date.now());
    const onVisibility = () =>
      document.visibilityState === "hidden" ? tracker.hidden(Date.now()) : tracker.visible(Date.now());
    const activityEvents = ["keydown", "pointerdown", "pointermove", "wheel", "scroll"] as const;
    for (const e of activityEvents) window.addEventListener(e, onActivity, { passive: true });
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      for (const e of activityEvents) window.removeEventListener(e, onActivity);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [telemetry]);

  function resetItem() {
    setItemType("full");
    setItemView(null);
    setParsonsLines([]);
    setSuggestion(null);
    suggestionRef.current = null;
    lastLoadAskRef.current = null;
    setHintFloor(0);
  }

  /** Ask the policy for a move; offer it unless it is "continue". */
  async function requestMove(trigger: PolicyTrigger) {
    const p = currentProblem;
    // Anchor trials are a controlled manipulation: no help is offered during them.
    if (!p || !sessionReady || p.move_on_at_ms != null || suggestionRef.current) return;
    if (trigger === "high_load" && isStudyOnly(itemType)) return;
    const now = Date.now();
    if (!shouldAsk(trigger, lastLoadAskRef.current, now)) return;
    if (trigger === "high_load") lastLoadAskRef.current = now;
    try {
      const d: PolicyDecision = await postJSON("/policy/decide", {
        session_id: sessionId,
        problem_id: p.id,
        trigger,
      });
      if (suggestionFor(d)) {
        suggestionRef.current = d;
        setSuggestion(d);
      }
    } catch {}
  }
  useEffect(() => {
    requestMoveRef.current = (t) => void requestMove(t);
  });

  function answerSuggestion(accepted: boolean) {
    const d = suggestion;
    if (!d) return;
    setSuggestion(null);
    suggestionRef.current = null;
    postJSON(`/policy/decisions/${d.decision_id}/response`, { accepted }).catch(() => {});
    if (!accepted) return;
    if (d.item_type) presentAs(d.item_type, 1, "policy");
    else if (d.action === "hint") {
      const first = currentProblem?.hints.find((h) => h.level === 1);
      if (first && hintFloor < 1) tlog("hint_open", { hint_id: first.id, problem_id: currentProblem?.id });
      setHintFloor(1);
    } else if (d.action === "harder") loadNextProblem(true);
  }

  /** Show the current problem as ``t``; the server builds the view and logs it. */
  async function presentAs(t: ItemType, level = 1, source: "learner" | "policy" = "learner") {
    if (!currentProblem || !sessionReady) return;
    try {
      const v: ItemView = await getJSON(
        `/problems/${currentProblem.id}/as/${t}?session_id=${encodeURIComponent(sessionId)}&level=${level}&source=${source}`,
      );
      setItemView(v);
      setItemType(t);
      setLastResult(null);
      setSubmitFailed(false);
      setLocalRun(null);
      let starter: string | null = null;
      if (t === "parsons") {
        const ls = v.lines ?? [];
        setParsonsLines(ls);
        starter = assembleParsons(ls);
      } else if (!isStudyOnly(t)) {
        starter = v.starter_code;
      }
      if (starter !== null) {
        setCode(starter);
        // Edit-trajectory telemetry measures distance from what the learner was given.
        if (problemRef.current) {
          problemRef.current.starter = starter;
          problemRef.current.lastSnapshot = starter;
        }
      }
    } catch {}
  }

  async function selectProblem(id: string) {
    // An anchor trial is part of the study design: it can't be swapped from the list.
    if (currentProblem?.move_on_at_ms != null) return;
    try {
      const p = await getJSON(`/problems/${id}`);
      resetItem();
      setCurrentProblem(p);
      setCode(p.starter_code);
      setLastResult(null);
      setSubmitFailed(false);
      setLocalRun(null);
    } catch {}
  }

  // compile_error / runtime_error are load-model features; emit them from
  // both local runs and graded submissions.
  function logErrorKind(
    kind: string | null | undefined,
    problemId: string,
    mode: "local" | "submit",
    message?: string,
  ) {
    const error_type = errorTypeOf(message);
    if (kind === "compile") tlog("compile_error", { problem_id: problemId, mode, error_type });
    else if (kind === "runtime") tlog("runtime_error", { problem_id: problemId, mode, error_type });
    else if (kind === "timeout") tlog("runtime_error", { problem_id: problemId, mode, timeout: true });
  }

  async function handleRunTests() {
    if (!currentProblem || runningLocal || submitting) return;
    setRunningLocal(true);
    tlog("run_code", {
      code_len: code.length,
      problem_id: currentProblem.id,
      mode: "local",
      changed_since_last_run: noteRun(code),
    });
    const req = {
      code,
      entry: currentProblem.function_name,
      kind: currentProblem.grader === "function" ? ("function" as const) : ("class" as const),
      tests: currentProblem.test_cases,
    };
    const r = currentProblem.language === "python" ? await runPythonTests(req) : await runTestsInWorker(req);
    setLocalRun(r);
    setRunningLocal(false);
    logErrorKind(r.errorKind, currentProblem.id, "local", r.fatal ?? r.outcomes.find((o) => o.error)?.error);
    if (r.errorKind === "wrong") {
      tlog("test_fail", { problem_id: currentProblem.id, passed: r.passed, total: r.total });
    }
  }

  async function handleSubmit() {
    if (!currentProblem || !sessionId || submitting) return;
    setSubmitting(true);
    setSubmitFailed(false);
    setLocalRun(null);
    tlog("run_code", {
      code_len: code.length,
      problem_id: currentProblem.id,
      mode: "submit",
      changed_since_last_run: noteRun(code),
    });

    try {
      const result: SubmissionResult = await postJSON("/problems/submit", {
        session_id: sessionId,
        problem_id: currentProblem.id,
        code,
        item_type: itemType,
      });
      setLastResult(result);
      logErrorKind(result.error_kind, currentProblem.id, "submit", result.errors?.[0]);
      tlog(result.correct ? "correct_answer" : "wrong_answer", {
        problem_id: currentProblem.id,
        tests_passed: result.tests_passed,
        tests_total: result.tests_total,
      });

      if (result.correct) {
        setSolvedIds((prev) => new Set([...prev, currentProblem.id]));
        if (schedulerRef.current?.dueAfterProblem(Date.now())) openProbe("after_problem");
        requestMove("next_problem");
      } else if (result.error_kind !== "infra") {
        requestMove("wrong_answer");
      }
    } catch (err) {
      console.warn("Submit failed:", errorMessage(err));
      setLastResult(null);
      setSubmitFailed(true);
    } finally {
      setSubmitting(false);
    }
  }

  async function loadNextProblem(harder = false) {
    if (!sessionId) return;
    try {
      // Use the choice the server made at submit time so the two never disagree.
      // During an anchor block, ask the server: it holds the open trial.
      // "harder" (the policy's move, accepted by the learner) asks for a level up.
      const nextId = harder || currentProblem?.move_on_at_ms != null ? null : lastResult?.next_problem_id;
      const p = await getJSON(
        nextId
          ? `/problems/${nextId}`
          : `/problems/next/${sessionId}?language=${currentProblem?.language ?? language}${harder ? "&harder=true" : ""}`,
      );
      setProblemFetchedAt(nowMs());
      resetItem();
      setCurrentProblem(p);
      setCode(p.starter_code);
      setLastResult(null);
      setSubmitFailed(false);
      setLocalRun(null);
    } catch {}
  }

  // Stable callback: a new function each render would restart the webcam processor.
  const onWebcamFeatures = useCallback((f: WebcamFeature) => {
    // On-device mode: into the local engine, never into the upload buffer.
    if (onDeviceRef.current) engine.add(f);
    else webcamBuf.current.push(f);
  }, [engine]);

  const onKeystrokeMetrics = useCallback(
    (metrics: KeystrokeSummary) => {
      tlog("keystroke_batch", { ...metrics, problem_id: problemRef.current?.id });
    },
    [tlog]
  );

  // Telemetry is optional (consent), so readiness doesn't wait for it.
  const ready = Boolean(sessionId);

  if (!ready) {
    return <PageMessage>Initializing session…</PageMessage>;
  }

  const suggestionCopy = suggestion ? suggestionFor(suggestion) : null;
  const nextReady = Boolean(lastResult?.correct && lastResult.next_problem_id);

  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      {banner}

      {/* From 1280 px: three columns. Below: gauge strip, problems row, work, then help. */}
      <div className="flex-1 xl:grid xl:grid-cols-[280px_minmax(0,1fr)_320px]">
        <aside aria-label="Load and problems" className="border-b border-line xl:border-b-0 xl:border-r">
          {showLoad && <LoadGauge load={load} history={loadHistory} />}
          <ProblemSidebar
            problems={problems}
            solvedIds={solvedIds}
            currentId={currentProblem?.id || null}
            onSelect={selectProblem}
          />
        </aside>

        <main ref={mainRef} id="main" tabIndex={-1} className="min-w-0 bg-surface px-4 py-8 outline-none md:px-8">
          <div className="mx-auto max-w-[840px] space-y-6">
            <div
              ref={descriptionRef}
              onPointerEnter={() => rereadRef.current?.pointerEnter(Date.now())}
              onPointerLeave={() => rereadRef.current?.pointerLeave(Date.now())}
            >
              <ProblemDescription
                problem={currentProblem}
                aside={
                  <LanguagePicker
                    value={language}
                    onChange={(l) => {
                      if (currentProblem?.move_on_at_ms != null) return; // not during an anchor trial
                      saveLanguage(l);
                      setLanguage(l);
                    }}
                  />
                }
              />
            </div>

            {currentProblem && currentProblem.move_on_at_ms == null && (
              <div role="group" aria-label="Practice as" className="flex flex-wrap items-center gap-2">
                <span className="w-full text-small text-dust sm:mr-1 sm:w-auto">Practice as</span>
                <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:flex-wrap">
                  {(Object.keys(ITEM_TYPE_LABELS) as ItemType[]).map((t) => (
                    <button
                      key={t}
                      type="button"
                      aria-pressed={itemType === t}
                      onClick={() => presentAs(t)}
                      disabled={!sessionReady}
                      className={`chip justify-center ${itemType === t ? "chip-on" : ""}`}
                    >
                      {ITEM_TYPE_LABELS[t]}
                    </button>
                  ))}
                </div>
                {itemType === "faded" && itemView?.level != null && (
                  <span className="flex items-center gap-2 text-small text-dust">
                    Blanked steps: {itemView.level} of {itemView.max_level}
                    <button
                      type="button"
                      aria-label="Fewer blanks"
                      disabled={itemView.level <= 1}
                      onClick={() => presentAs("faded", itemView.level! - 1)}
                      className="chip w-10 justify-center disabled:opacity-60"
                    >
                      −
                    </button>
                    <button
                      type="button"
                      aria-label="More blanks"
                      disabled={itemView.level >= itemView.max_level}
                      onClick={() => presentAs("faded", itemView.level! + 1)}
                      className="chip w-10 justify-center disabled:opacity-60"
                    >
                      +
                    </button>
                  </span>
                )}
              </div>
            )}

            <div>
              {itemView && isStudyOnly(itemType) ? (
                <WorkedExample
                  key={`${itemView.problem_id}:${itemType}`}
                  view={itemView}
                  stepwise={itemType === "subgoals"}
                  onTryIt={() => presentAs("completion")}
                />
              ) : itemType === "parsons" ? (
                <ParsonsBoard
                  lines={parsonsLines}
                  onChange={(ls) => {
                    setParsonsLines(ls);
                    setCode(assembleParsons(ls));
                  }}
                />
              ) : (
                <>
                  <p aria-hidden="true" className="mb-2 text-small font-semibold text-chalk">
                    Code editor
                  </p>
                  <CodeEditor
                    value={code}
                    onChange={handleCodeChange}
                    onKeystrokeMetrics={onKeystrokeMetrics}
                    language={currentProblem?.language ?? "javascript"}
                  />
                </>
              )}
            </div>

            {!isStudyOnly(itemType) && (
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={handleRunTests}
                  // aria-disabled, not disabled: a disabled button drops keyboard and screen-reader focus.
                  aria-disabled={runningLocal || submitting}
                  title="Runs the visible tests in your browser. Doesn't count as a submission."
                  className="btn-secondary flex-1 sm:flex-none"
                >
                  {runningLocal ? "Running..." : "Run tests"}
                </button>
                <button
                  type="button"
                  onClick={handleSubmit}
                  aria-disabled={submitting}
                  className={`${nextReady ? "btn-secondary" : "btn-primary"} flex-1 sm:flex-none`}
                >
                  {submitting ? "Running..." : "Submit"}
                </button>
                {moveOnIn !== null &&
                  !lastResult?.correct &&
                  (moveOnIn > 0 ? (
                    <span className="flex items-center gap-2 text-ui text-chalk">
                      <ClockIcon className="text-dust" />
                      Stuck? You can move on in {formatRemaining(moveOnIn)}.
                    </span>
                  ) : (
                    <button type="button" onClick={() => loadNextProblem()} className="btn-secondary">
                      Move on
                    </button>
                  ))}
              </div>
            )}

            {/* Always rendered, so screen readers announce the run when its text appears. */}
            <div aria-live="polite">
              {localRun && (
                <Banner
                  tone="info"
                  className="px-0"
                  title={
                    <>
                      <span className="font-semibold">
                        Local run: {localRun.passed}/{localRun.total} visible tests passed
                      </span>{" "}
                      (not submitted)
                    </>
                  }
                >
                  {localRun.fatal && <div className="mt-1 font-mono text-small text-chalk">{localRun.fatal}</div>}
                  {localRun.outcomes.map((o, i) =>
                    o.pass ? null : (
                      <div key={i} className="mt-1 font-mono text-small text-chalk">
                        Test {i + 1}:{" "}
                        {o.error ?? `expected ${JSON.stringify(currentProblem?.test_cases[i]?.expected)}, got ${o.got}`}
                      </div>
                    ),
                  )}
                </Banner>
              )}
            </div>

            {/* Always rendered, so screen readers announce the result when it appears. */}
            <div role="status" data-testid="submit-result" className={lastResult || submitFailed ? "" : "sr-only"}>
              {submitFailed && (
                <Banner tone="error" title="We couldn’t check your answer.">
                  <p className="text-small text-chalk">Your code is still here. Try Submit again in a moment.</p>
                </Banner>
              )}
              {lastResult && (
                <Banner
                  tone={lastResult.correct ? "correct" : "wrong"}
                  title={
                    <>
                      <span className="font-semibold">
                        {lastResult.correct
                          ? `Correct! (${lastResult.tests_passed}/${lastResult.tests_total} tests passed)`
                          : `Wrong (${lastResult.tests_passed}/${lastResult.tests_total} passed)`}
                      </span>
                      {lastResult.hidden_total ? (
                        <> incl. hidden {lastResult.hidden_passed ?? 0}/{lastResult.hidden_total}</>
                      ) : null}
                    </>
                  }
                  action={
                    nextReady ? (
                      <button type="button" onClick={() => loadNextProblem()} className="btn-primary -my-1">
                        Next Problem
                      </button>
                    ) : undefined
                  }
                >
                  {lastResult.errors.map((e, i) => (
                    <div key={i} className="mt-1 whitespace-pre-wrap break-words font-mono text-small text-chalk">
                      {e}
                    </div>
                  ))}
                </Banner>
              )}
            </div>

            {suggestion && suggestionCopy && (
              <div
                role="status"
                data-testid="policy-suggestion"
                className="flex flex-wrap items-center gap-x-5 gap-y-3 rounded-panel border border-butter px-5 py-4"
              >
                <BulbIcon className="text-butter" />
                <div className="min-w-[200px] flex-1">
                  <div className="font-head text-heading font-bold text-chalk">{suggestionCopy.title}</div>
                  <div className="text-small text-dust">{suggestionCopy.body}</div>
                </div>
                <div className="flex items-center gap-1">
                  <button type="button" onClick={() => answerSuggestion(true)} className="btn-primary">
                    {suggestionCopy.accept}
                  </button>
                  <button type="button" onClick={() => answerSuggestion(false)} className="btn-text">
                    No thanks
                  </button>
                </div>
              </div>
            )}

            {/* Effort rating: the same Paas prompt, on demand */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
              <span className="text-small text-dust">
                We&apos;ll ask how hard you&apos;re working every few minutes. You can also tell us any time.
              </span>
              <button
                type="button"
                ref={rateRef}
                onClick={() => openProbe("manual")}
                disabled={!sessionReady}
                aria-disabled={probe !== null}
                className={probe !== null ? "btn-off" : "btn-secondary"}
              >
                Rate my effort
              </button>
            </div>
          </div>
        </main>

        {/* Help: AI tutor first (its error message says "use the hints below"), then hints, then webcam. */}
        <aside aria-label="Help" className="grid gap-x-8 px-4 pb-8 md:grid-cols-2 md:px-8 xl:block xl:px-6">
          {aiTutor && sessionId && currentProblem && (
            <AiTutorPanel
              key={`ai:${currentProblem.id}`}
              sessionId={sessionId}
              problemId={currentProblem.id}
              code={code}
              errors={tutorErrors(lastResult)}
            />
          )}
          <HintPanel
            key={`hints:${currentProblem?.id ?? "none"}`}
            revealTo={hintFloor}
            hints={currentProblem?.hints || []}
            onHintOpen={(hintId) => tlog("hint_open", { hint_id: hintId, problem_id: currentProblem?.id })}
          />
          <div className="md:col-span-2">
            <WebcamPanel
              enabled={consentWebcam}
              onEnabledChange={(on) => {
                setConsentWebcam(on);
                // Turning the camera off discards anything not yet sent.
                if (!on) webcamBuf.current = [];
                tlog("consent_webcam_changed", { enabled: on });
              }}
              mode={webcamMode}
              onModeChange={(m) => {
                setWebcamMode(m);
                saveWebcamMode(m);
                webcamBuf.current = [];
              }}
              studyAllowed={consent.webcam}
              onFeatures={onWebcamFeatures}
              device={deviceInfo}
              onShareChange={setDeviceShare}
              onForget={forgetDevice}
            />
          </div>
        </aside>
      </div>
      {/* Always on the page, so a screen reader reads it when the prompt appears or closes. */}
      <div role="status" className="sr-only">
        {probe ? `Effort check: ${PROBE_QUESTION[probe.trigger]} Rate it from 1 to 9 at the end of the page.` : probeNote}
      </div>
      {probe && <EffortProbe key={probe.promptedAt} trigger={probe.trigger} onAnswer={answerProbe} />}
    </div>
  );
}

/** What the LLM tutor is told went wrong in the last run (nothing after a correct one). */
function tutorErrors(r: SubmissionResult | null): string[] {
  if (!r || r.correct) return [];
  return r.errors.length > 0 ? r.errors : [`${r.tests_passed} of ${r.tests_total} tests passed`];
}
