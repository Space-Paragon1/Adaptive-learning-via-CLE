import csv
import io

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import anchor, crud, models, policy, research, schemas
from ..auth import require_researcher
from ..db import get_db
from ..features import SessionWindows
from ..labels import all_labels
from ..load_features import LoadFeatures
from ..ml_inference import predict_load

# Research data: researchers and admins only.
router = APIRouter(prefix="/analytics", tags=["analytics"], dependencies=[Depends(require_researcher)])


@router.get("/sessions", response_model=list[schemas.SessionSummary])
def list_sessions(limit: int = 100, offset: int = 0, db: Session = Depends(get_db)):
    return crud.get_all_sessions_summary(db, limit=limit, offset=offset)


@router.get("/sessions/{session_id}/timeline")
def session_timeline(session_id: str, db: Session = Depends(get_db)):
    windows = SessionWindows(db, session_id)  # two queries for the whole timeline
    if not windows.events:
        return {"points": []}

    sess = db.get(models.Session, session_id)
    owner = sess.user_id if sess else None
    lf = LoadFeatures(db)
    start_ts = windows.events[0].ts_ms
    end_ts = windows.events[-1].ts_ms
    step = 5000  # 5s intervals

    points = []
    t = start_ts
    while t <= end_ts:
        score, conf, label, _ = predict_load(lf.from_windows(windows, owner, t))
        points.append({
            "ts_ms": t,
            "seconds": round((t - start_ts) / 1000, 1),
            "load_score": round(score, 3),
            "label": label,
            "confidence": round(conf, 3),
        })
        t += step

    return {"session_id": session_id, "points": points}


@router.get("/aggregate", response_model=schemas.AggregateStats)
def aggregate_stats(db: Session = Depends(get_db)):
    return crud.get_aggregate_stats(db)


@router.get("/feature_correlations")
def feature_correlations(db: Session = Depends(get_db)):
    labels = all_labels(db)
    if not labels:
        return {"correlations": {}, "sample_size": 0}

    feature_names = [
        "compile_errors", "runtime_errors", "wrong", "correct",
        "hint_open", "pause_mean_ms", "delete_ratio",
        "face_present", "gaze_on_screen", "blink_rate", "head_motion", "away_events",
    ]
    feature_sums = {f: 0.0 for f in feature_names}
    effort_sum = 0.0
    n = 0

    data = []
    windows: SessionWindows | None = None
    for lbl in labels:
        # Labels are sorted by session, so each session's data is loaded once.
        if windows is None or windows.session_id != lbl.session_id:
            windows = SessionWindows(db, lbl.session_id)
        # The window the label describes (Paas probes: up to 3 min before the prompt).
        feat = windows.features(lbl.ts_ms, lbl.window_ms)
        data.append((feat, lbl.effort))
        for f in feature_names:
            feature_sums[f] += feat.get(f, 0)
        effort_sum += lbl.effort
        n += 1

    if n < 2:
        return {"correlations": {f: 0.0 for f in feature_names}, "sample_size": n}

    # Compute Pearson r for each feature vs effort
    effort_mean = effort_sum / n
    feature_means = {f: feature_sums[f] / n for f in feature_names}

    correlations = {}
    for f in feature_names:
        cov = 0.0
        var_f = 0.0
        var_e = 0.0
        for feat, rating in data:
            fv = feat.get(f, 0) - feature_means[f]
            ev = rating - effort_mean
            cov += fv * ev
            var_f += fv * fv
            var_e += ev * ev
        denom = (var_f * var_e) ** 0.5
        correlations[f] = round(cov / denom, 3) if denom > 0 else 0.0

    return {"correlations": correlations, "sample_size": n}


@router.get("/ab_results")
def ab_results(db: Session = Depends(get_db)):
    """Aggregate variant stats across all experiments for the dashboard."""
    return {"variants": crud.variant_submission_stats(db)}


@router.get("/problem_load")
def problem_load(experiment_id: str | None = None, db: Session = Depends(get_db)):
    """Load per problem (and per arm, for an experiment): the dashboard heatmap."""
    return research.problem_load(db, experiment_id)


@router.get("/anchor")
def anchor_validity(experiment_id: str, db: Session = Depends(get_db)):
    """Objective anchor: does estimated load separate known-hard from known-easy trials?"""
    return anchor.validity(db, experiment_id)


@router.get("/policy")
def policy_report(db: Session = Depends(get_db)):
    """Logged instructional moves and their rewards, with off-policy (IPS) value estimates."""
    return policy.ips_report(db)


@router.get("/export/csv")
def export_csv(db: Session = Depends(get_db)):
    events = db.execute(select(models.Event).order_by(models.Event.ts_ms)).scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["session_id", "ts_ms", "event_name", "payload"])
    for e in events:
        writer.writerow([e.session_id, e.ts_ms, e.name, str(e.payload)])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=adaptive_load_events.csv"},
    )
