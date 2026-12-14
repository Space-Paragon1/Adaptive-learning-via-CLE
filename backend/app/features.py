from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Event, WebcamFeature

WINDOW_MS = 10_000  # 10s


def compute_features(events: Iterable[Event], webcam: Sequence[WebcamFeature]) -> dict:
    """Feature vector for the events and webcam rows of one window."""
    names = []
    pauses = []
    iki_medians = []
    deletes = 0
    typed = 0
    long_pauses = 0
    idle_ms = 0.0
    tab_hidden_ms = 0.0
    runs_unchanged = 0
    edit_churn = 0
    edit_reverts = 0
    rereads = 0
    reread_ms = 0.0
    last_from_start: dict[str, int] = {}
    for e in events:
        names.append(e.name)
        p = e.payload or {}
        if e.name == "keystroke_batch":
            pauses.append(float(p.get("pause_mean_ms", 0)))
            if p.get("iki_count"):
                iki_medians.append(float(p.get("iki_median_ms", 0)))
            deletes += int(p.get("deletes", 0))
            typed += int(p.get("chars_typed", 0))
            long_pauses += int(p.get("long_pauses", 0))
        elif e.name == "idle":
            idle_ms += float(p.get("duration_ms", 0))
        elif e.name == "visibility_change" and p.get("state") == "visible":
            tab_hidden_ms += float(p.get("hidden_ms", 0))
        elif e.name == "run_code" and p.get("changed_since_last_run") is False:
            runs_unchanged += 1
        elif e.name == "edit_progress":
            edit_churn += int(p.get("edit_distance_from_last", 0))
            pid = str(p.get("problem_id", ""))
            d = int(p.get("edit_distance_from_start", 0))
            # Moving back toward the starter code: undoing work, often a restart.
            if pid in last_from_start and d < last_from_start[pid]:
                edit_reverts += 1
            last_from_start[pid] = d
        elif e.name == "problem_reread":
            rereads += 1
            reread_ms += float(p.get("dwell_ms") or 0)

    pause_mean = sum(pauses) / len(pauses) if pauses else 0.0
    delete_ratio = (deletes / max(typed, 1)) if typed else 0.0
    iki_median = sum(iki_medians) / len(iki_medians) if iki_medians else 0.0

    if webcam:
        n = len(webcam)
        face_present = sum(w.face_present for w in webcam) / n
        gaze_on_screen = sum(w.gaze_on_screen for w in webcam) / n
        gaze_dispersion = sum(w.gaze_dispersion for w in webcam) / n
        # Windows before blink calibration report 0, which isn't a measurement.
        blink_rows = [w for w in webcam if w.calibrated is not False]
        blink_rate = sum(w.blink_rate for w in blink_rows) / len(blink_rows) if blink_rows else 0.0
        head_motion = sum(w.head_motion for w in webcam) / n
        away_events = sum(w.away_events for w in webcam)
    else:
        face_present = gaze_on_screen = gaze_dispersion = blink_rate = head_motion = 0.0
        away_events = 0

    return {
        "compile_errors": names.count("compile_error"),
        "runtime_errors": names.count("runtime_error"),
        "wrong": names.count("wrong_answer"),
        "correct": names.count("correct_answer"),
        "hint_open": names.count("hint_open"),
        "run_code": names.count("run_code"),
        "pause_mean_ms": pause_mean,
        "delete_ratio": delete_ratio,
        "face_present": face_present,
        "gaze_on_screen": gaze_on_screen,
        "gaze_dispersion": gaze_dispersion,
        "blink_rate": blink_rate,
        "head_motion": head_motion,
        "away_events": away_events,
        # Event schema v2 signals (zero for v1 data).
        "iki_median_ms": iki_median,
        "long_pauses": long_pauses,
        "idle_ms": idle_ms,
        "tab_switches": sum(
            1 for e in events if e.name == "visibility_change" and (e.payload or {}).get("state") == "hidden"
        ),
        "tab_hidden_ms": tab_hidden_ms,
        "runs_without_change": runs_unchanged,
        # Event schema v3.
        "edit_churn": edit_churn,
        "edit_reverts": edit_reverts,
        "rereads": rereads,
        "reread_ms": reread_ms,
    }


def aggregate_window(db: Session, session_id: str, end_ts_ms: int) -> dict:
    """Features for the WINDOW_MS ending at ``end_ts_ms`` (two queries)."""
    start_ts = end_ts_ms - WINDOW_MS
    events = db.execute(
        select(Event).where(Event.session_id == session_id, Event.ts_ms >= start_ts, Event.ts_ms <= end_ts_ms)
    ).scalars().all()
    webcam = db.execute(
        select(WebcamFeature).where(
            WebcamFeature.session_id == session_id,
            WebcamFeature.ts_ms >= start_ts,
            WebcamFeature.ts_ms <= end_ts_ms,
        )
    ).scalars().all()
    return compute_features(events, webcam)


class SessionWindows:
    """All of one session's events and webcam rows, loaded once (two queries).

    Use it to compute many windows for the same session without a query per
    window, e.g. a load timeline or one window per effort label.
    """

    def __init__(self, db: Session | None, session_id: str, since_ms: int | None = None,
                 until_ms: int | None = None):
        """Load the session's rows, or only those in [since_ms, until_ms] when given."""
        self.session_id = session_id
        if db is None:  # filled by from_rows
            self.events, self.webcam = [], []
        else:
            ev = select(Event).where(Event.session_id == session_id)
            wc = select(WebcamFeature).where(WebcamFeature.session_id == session_id)
            if since_ms is not None:
                ev, wc = ev.where(Event.ts_ms >= since_ms), wc.where(WebcamFeature.ts_ms >= since_ms)
            if until_ms is not None:
                ev, wc = ev.where(Event.ts_ms <= until_ms), wc.where(WebcamFeature.ts_ms <= until_ms)
            self.events = list(db.execute(ev.order_by(Event.ts_ms)).scalars())
            self.webcam = list(db.execute(wc.order_by(WebcamFeature.ts_ms)).scalars())
        self._index()

    @classmethod
    def from_rows(cls, session_id: str, events: Sequence[Event], webcam: Sequence[WebcamFeature]) -> "SessionWindows":
        w = cls(None, session_id)
        w.events = sorted(events, key=lambda e: e.ts_ms)
        w.webcam = sorted(webcam, key=lambda r: r.ts_ms)
        w._index()
        return w

    def _index(self) -> None:
        self._event_ts = [e.ts_ms for e in self.events]
        self._webcam_ts = [w.ts_ms for w in self.webcam]

    def features(self, end_ts_ms: int, window_ms: int = WINDOW_MS) -> dict:
        start = end_ts_ms - window_ms
        ev = self.events[bisect_left(self._event_ts, start):bisect_right(self._event_ts, end_ts_ms)]
        wc = self.webcam[bisect_left(self._webcam_ts, start):bisect_right(self._webcam_ts, end_ts_ms)]
        return compute_features(ev, wc)


def heuristic_load_score(feat: dict) -> tuple[float, float, str, str | None]:
    """
    Returns: (score 0..1, confidence 0..1, label, recommended_action)
    """
    # High load signals: errors, wrong, lots of hints, long pauses, away events, low face_present
    score = 0.0
    score += 0.18 * min(feat["compile_errors"], 3)
    score += 0.12 * min(feat["runtime_errors"], 3)
    score += 0.20 * min(feat["wrong"], 3)
    score += 0.10 * min(feat["hint_open"], 4)
    score += 0.10 * min(feat["pause_mean_ms"] / 1500.0, 2.0)
    score += 0.08 * min(feat["delete_ratio"] / 0.25, 2.0)
    score += 0.10 * min(feat["away_events"], 3)
    score += 0.12 * min(feat["head_motion"] / 1.0, 2.0)
    score -= 0.08 * min(feat["correct"], 3)
    score -= 0.10 * min(feat["gaze_on_screen"], 1.0)
    score -= 0.08 * min(feat["face_present"], 1.0)

    # normalize-ish
    score = max(0.0, min(1.0, score / 1.2))

    if score < 0.33:
        label = "LOW"
    elif score < 0.66:
        label = "MED"
    else:
        label = "HIGH"

    # confidence: higher if we have both telemetry + webcam presence
    confidence = 0.55
    if feat["face_present"] > 0.2:
        confidence += 0.15
    if (feat["compile_errors"] + feat["wrong"] + feat["run_code"] + feat["hint_open"]) > 0:
        confidence += 0.15
    confidence = min(0.95, confidence)

    action = None
    if label == "HIGH" and (feat["compile_errors"] + feat["wrong"]) >= 2:
        action = "DECOMPOSE_TASK"
    elif label == "HIGH" and feat["hint_open"] >= 2:
        action = "WORKED_EXAMPLE"
    elif label == "LOW" and feat["correct"] >= 1:
        action = "HARDER_NEXT"

    return score, confidence, label, action
