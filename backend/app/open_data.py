"""Open research dataset release (``python -m app.cli release --out DIR``).

Who is in it: students whose latest consent says ``participate`` and
``share_data`` (opt-in, docs/open_science/DATASHEET.md). Telemetry-derived
files only include learners whose latest consent still allows telemetry;
webcam numbers only those who still allow the webcam.

De-identification:

- **Codes, not ids.** Participants and sessions get codes from a random salt
  made for this release and then thrown away, so codes can't be linked to
  user ids, to the study export's pseudonyms, or to another release.
- **No direct identifiers.** No email, name, user id, IP or submitted code.
- **No dates.** Times are milliseconds since the start of the session.
- **Payload allowlist.** Event payloads keep only the fields in
  ``PAYLOAD_FIELDS``; anything else an old client sent is dropped.
- **Small releases are refused** below ``MIN_PARTICIPANTS`` people.

MANIFEST.json records each file's rows, columns and SHA-256.
"""
from __future__ import annotations

import csv
import hashlib
import json
import secrets
import shutil
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models, study, training_data
from .consent import CONSENT_VERSION
from .event_schema import EVENT_SCHEMA_VERSION

MIN_PARTICIPANTS = 5
DATASHEET = Path(__file__).resolve().parents[2] / "docs" / "open_science" / "DATASHEET.md"

# Event payload fields that may be released (app/event_schema.py). Everything is
# a count, a timing, a flag, an item id or a closed vocabulary: no free text.
PAYLOAD_FIELDS = {
    "problem_id", "difficulty", "chars_typed", "deletes", "pause_mean_ms", "iki_count", "iki_mean_ms",
    "iki_median_ms", "iki_p90_ms", "iki_max_ms", "long_pauses", "latency_ms", "code_len", "mode",
    "changed_since_last_run", "timeout", "error_type", "passed", "total", "tests_passed", "tests_total",
    "hint_id", "rating_1_7", "enabled", "duration_ms", "state", "hidden_ms", "edit_distance_from_last",
    "edit_distance_from_start", "via", "consent_webcam",
}

WEBCAM_COLUMNS = ["face_present", "gaze_on_screen", "gaze_dispersion", "blink_rate", "head_motion",
                  "away_events", "frames", "fps", "calibrated"]


# Base webcam features (app/features.py); windows.csv also has 60 s / 180 s and z-scored versions.
WEBCAM_FEATURES = {"face_present", "gaze_on_screen", "gaze_dispersion", "blink_rate", "head_motion", "away_events"}


def _is_webcam_feature(column: str) -> bool:
    base = column.removeprefix("z_").removesuffix("_60s").removesuffix("_180s")
    return base in WEBCAM_FEATURES


class ReleaseRefused(Exception):
    pass


def _ms(dt: datetime | None) -> int | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return int(dt.timestamp() * 1000)


def eligible(db: Session) -> dict[str, models.ConsentRecord]:
    """Student user id -> latest consent record, for those who opted in to sharing."""
    C, U = models.ConsentRecord, models.User
    latest = select(C.user_id, func.max(C.id).label("id")).group_by(C.user_id).subquery()
    rows = db.execute(
        select(C).join(latest, latest.c.id == C.id).join(U, U.id == C.user_id).where(U.role == "student")
    ).scalars()
    return {r.user_id: r for r in rows if r.participate and r.share_data}


def _write(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> dict[str, Any]:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return {"rows": len(rows), "columns": columns, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def release(db: Session, out: Path | str, min_participants: int = MIN_PARTICIPANTS,
            salt: str | None = None) -> dict[str, Any]:
    """Write the dataset to ``out`` (created; must be empty) and return the manifest."""
    out = Path(out)
    consent = eligible(db)
    if len(consent) < min_participants:
        raise ReleaseRefused(f"{len(consent)} participant(s) opted in to open data; at least "
                             f"{min_participants} are needed for a release")
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ReleaseRefused(f"{out} is not empty")

    salt = salt or secrets.token_hex(16)  # never written anywhere

    def code(prefix: str, raw: str) -> str:
        return prefix + hashlib.sha256(f"{salt}:{raw}".encode()).hexdigest()[:10]

    users = sorted(consent)
    telemetry_ok = {u for u in users if consent[u].telemetry}
    webcam_ok = {u for u in users if consent[u].webcam}
    pcode = {u: code("P", u) for u in users}

    S, E = models.Session, models.Event
    sessions = db.execute(
        select(S.id, S.user_id, S.created_at).where(S.user_id.in_(users)).order_by(S.created_at, S.id)
    ).all()
    owner = {sid: uid for sid, uid, _ in sessions}
    sids = list(owner)
    first_event = dict(db.execute(
        select(E.session_id, func.min(E.ts_ms)).where(E.session_id.in_(sids)).group_by(E.session_id)
    ).tuples().all()) if sids else {}
    start = {sid: first_event.get(sid) or _ms(created) or 0 for sid, _, created in sessions}
    scode = {sid: code("S", sid) for sid in sids}

    files: dict[str, Any] = {}

    # sessions.csv
    index: dict[str, int] = defaultdict(int)
    session_rows = []
    for sid, uid, _ in sessions:
        index[uid] += 1
        session_rows.append({"session": scode[sid], "participant": pcode[uid], "session_index": index[uid]})
    files["sessions.csv"] = _write(out / "sessions.csv", ["session", "participant", "session_index"], session_rows)

    # events.csv
    event_rows = []
    tel_sids = [s for s in sids if owner[s] in telemetry_ok]
    if tel_sids:
        for sid, ts, name, payload in db.execute(
                select(E.session_id, E.ts_ms, E.name, E.payload).where(E.session_id.in_(tel_sids))
                .order_by(E.session_id, E.ts_ms, E.id)):
            kept = {k: v for k, v in (payload or {}).items() if k in PAYLOAD_FIELDS}
            event_rows.append({"session": scode[sid], "t_ms": ts - start[sid], "event": name,
                               "payload": json.dumps(kept, sort_keys=True)})
    files["events.csv"] = _write(out / "events.csv", ["session", "t_ms", "event", "payload"], event_rows)

    # webcam.csv
    W = models.WebcamFeature
    cam_sids = [s for s in sids if owner[s] in webcam_ok]
    cam_rows = []
    if cam_sids:
        for w in db.execute(select(W).where(W.session_id.in_(cam_sids)).order_by(W.session_id, W.ts_ms)).scalars():
            row = {"session": scode[w.session_id], "t_ms": w.ts_ms - start[w.session_id]}
            row.update({c: getattr(w, c) for c in WEBCAM_COLUMNS})
            cam_rows.append(row)
    files["webcam.csv"] = _write(out / "webcam.csv", ["session", "t_ms", *WEBCAM_COLUMNS], cam_rows)

    # submissions.csv (never the code)
    Sub = models.Submission
    sub_cols = ["problem_id", "problem_version", "item_type", "correct", "tests_passed", "tests_total",
                "hidden_passed", "hidden_total"]
    sub_rows = []
    if sids:
        for s in db.execute(select(Sub).where(Sub.session_id.in_(sids)).order_by(Sub.session_id, Sub.id)).scalars():
            t = _ms(s.submitted_at)
            row = {"session": scode[s.session_id],
                   "t_ms": None if t is None else max(0, t - start[s.session_id])}
            row.update({c: getattr(s, c) for c in sub_cols})
            row["correct"] = int(bool(row["correct"]))
            sub_rows.append(row)
    files["submissions.csv"] = _write(out / "submissions.csv", ["session", "t_ms", *sub_cols], sub_rows)

    # windows.csv: the load model's training rows (features at each self-report).
    win_cols = ["participant", "session", *[c for c in training_data.COLUMNS
                                            if c not in ("participant", "session_id")]]
    win_rows = []
    for r in training_data.build_rows(db):
        uid = r["participant"]
        if uid not in telemetry_ok or r["session_id"] not in scode:
            continue
        sid = r["session_id"]
        row = dict(r, participant=pcode[uid], session=scode[sid], ts_ms=r["ts_ms"] - start[sid])
        if uid not in webcam_ok:  # webcam-derived features only with (current) webcam consent
            row.update({k: None for k in row if _is_webcam_feature(k)})
        win_rows.append(row)
    files["windows.csv"] = _write(out / "windows.csv", win_cols, win_rows)

    # participants.csv: study arm, tests and surveys, one row per experiment taken part in.
    exps = db.execute(select(models.Experiment.id).order_by(models.Experiment.created_at,
                                                            models.Experiment.id)).scalars().all()
    measure_cols = [c for c in study.PARTICIPANT_COLUMNS if c != "participant"]
    part_rows = []
    for i, exp_id in enumerate(exps, start=1):
        by_pseudonym = {study.pseudonym(exp_id, u): u for u in users}
        for r in study.participant_rows(db, exp_id):
            uid = by_pseudonym.get(r["participant"])
            if uid is not None:
                part_rows.append(dict(r, participant=pcode[uid], experiment=f"E{i}"))
    present = {r["participant"] for r in part_rows}
    part_rows += [{"participant": pcode[u], "experiment": None} for u in users if pcode[u] not in present]
    files["participants.csv"] = _write(out / "participants.csv", ["participant", "experiment", *measure_cols],
                                       part_rows)

    if DATASHEET.exists():
        shutil.copy(DATASHEET, out / "DATASHEET.md")

    manifest = {
        "name": "Adaptive Load Tutor open dataset",
        "released": datetime.now(UTC).strftime("%Y-%m"),
        "participants": len(users),
        "sessions": len(sids),
        "consent_version": CONSENT_VERSION,
        "event_schema_version": EVENT_SCHEMA_VERSION,
        "time": "t_ms / ts_ms are milliseconds since the session's first event; no dates are included",
        "min_participants": min_participants,
        "files": files,
    }
    (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
