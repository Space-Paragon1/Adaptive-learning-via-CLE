"""Open dataset release (app/open_data.py): opt-in only, de-identified, reproducible files."""
import csv
import hashlib
import json

import pytest
from sqlalchemy.orm import sessionmaker

from app import cli, models, open_data
from app.consent import CONSENT_VERSION

T0 = 1_760_000_000_000  # an absolute server time that must not appear in the release


def _consent(c, **choices):
    body = {"consent_version": CONSENT_VERSION, "age_confirmed": True, "participate": True,
            "telemetry": True, "webcam": True, "share_data": True}
    body.update(choices)
    assert c.post("/me/consent", json=body).status_code == 200


def _activity(db, uid, sid):
    db.add(models.Session(id=sid, user_id=uid, consent_webcam=True))
    db.add(models.Event(session_id=sid, ts_ms=T0, name="problem_start",
                        payload={"problem_id": "sum_two", "note": "free text that must not leak"}))
    for k in range(1, 8):
        db.add(models.Event(session_id=sid, ts_ms=T0 + k * 5_000, name="keystroke_batch",
                            payload={"chars_typed": 12, "deletes": 2, "problem_id": "sum_two"}))
    db.add(models.WebcamFeature(session_id=sid, ts_ms=T0 + 28_000, face_present=1.0, blink_rate=0.3))
    db.add(models.Submission(session_id=sid, problem_id="sum_two", code="SECRET_CODE // alice", correct=True,
                             tests_passed=3, tests_total=3))
    db.add(models.EffortLabel(session_id=sid, ts_ms=T0 + 30_000, rating_1_7=5))


@pytest.fixture()
def cohort(make_client, test_db):
    """6 opted-in learners (one without webcam consent), 1 who declined sharing, 1 researcher."""
    learners = []
    for i in range(6):
        c = make_client("student")
        _consent(c, webcam=i != 0)
        learners.append(c)
    declined = make_client("student")  # default consent: share_data false
    staff = make_client("researcher")
    _consent(staff)
    for i, c in enumerate([*learners, declined, staff]):
        _activity(test_db, c.user.id, f"sess-{i}")
    test_db.commit()
    return learners, declined, staff


def _read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def test_release_contains_only_opted_in_learners(cohort, test_db, tmp_path):
    learners, declined, staff = cohort
    m = open_data.release(test_db, tmp_path / "rel", salt="fixed")
    assert m["participants"] == 6 and m["sessions"] == 6
    sessions = _read(tmp_path / "rel" / "sessions.csv")
    assert len({s["participant"] for s in sessions}) == 6
    raw = "".join(p.read_text() for p in (tmp_path / "rel").iterdir())
    for c in (*learners, declined, staff):
        assert c.user.id not in raw and c.user.email not in raw
    assert "sess-6" not in raw and "sess-7" not in raw  # no raw session ids at all
    for i in range(6):
        assert f"sess-{i}" not in raw


def test_release_is_de_identified(cohort, test_db, tmp_path):
    open_data.release(test_db, tmp_path / "rel")
    raw = "".join(p.read_text() for p in (tmp_path / "rel").iterdir())
    assert "SECRET_CODE" not in raw and "alice" not in raw          # no submitted code
    assert "free text" not in raw and '"note"' not in raw            # payload allowlist
    assert str(T0)[:6] not in raw                                     # no absolute times

    events = _read(tmp_path / "rel" / "events.csv")
    assert min(int(e["t_ms"]) for e in events) == 0
    first = next(e for e in events if e["event"] == "problem_start")
    assert json.loads(first["payload"]) == {"problem_id": "sum_two"}

    subs = _read(tmp_path / "rel" / "submissions.csv")
    assert len(subs) == 6 and all(s["correct"] == "1" for s in subs)
    assert "code" not in subs[0]


def test_webcam_data_follows_current_webcam_consent(cohort, test_db, tmp_path):
    learners, _, _ = cohort
    open_data.release(test_db, tmp_path / "rel", salt="fixed")
    no_cam = "P" + hashlib.sha256(f"fixed:{learners[0].user.id}".encode()).hexdigest()[:10]
    sessions = {s["session"]: s["participant"] for s in _read(tmp_path / "rel" / "sessions.csv")}
    cam = _read(tmp_path / "rel" / "webcam.csv")
    assert len(cam) == 5 and all(sessions[r["session"]] != no_cam for r in cam)

    windows = _read(tmp_path / "rel" / "windows.csv")
    assert len(windows) == 6
    masked = next(w for w in windows if w["participant"] == no_cam)
    assert masked["face_present"] == "" and masked["z_blink_rate_60s"] == ""
    other = next(w for w in windows if w["participant"] != no_cam)
    assert float(other["face_present"]) == 1.0
    # Telemetry is kept.
    assert masked["delete_ratio"] != "" and float(masked["delete_ratio"]) == float(other["delete_ratio"])


def test_codes_change_between_releases(cohort, test_db, tmp_path):
    open_data.release(test_db, tmp_path / "a")
    open_data.release(test_db, tmp_path / "b")
    a = {r["participant"] for r in _read(tmp_path / "a" / "sessions.csv")}
    b = {r["participant"] for r in _read(tmp_path / "b" / "sessions.csv")}
    assert a.isdisjoint(b)


def test_manifest_checksums_match(cohort, test_db, tmp_path):
    m = open_data.release(test_db, tmp_path / "rel")
    saved = json.loads((tmp_path / "rel" / "MANIFEST.json").read_text())
    assert saved["participants"] == m["participants"] == 6
    assert saved["consent_version"] == CONSENT_VERSION
    for name, f in saved["files"].items():
        assert hashlib.sha256((tmp_path / "rel" / name).read_bytes()).hexdigest() == f["sha256"]
    assert (tmp_path / "rel" / "DATASHEET.md").exists()


def test_small_or_dirty_releases_are_refused(make_client, test_db, tmp_path):
    for _ in range(3):
        _consent(make_client("student"))
    with pytest.raises(open_data.ReleaseRefused, match="at least 5"):
        open_data.release(test_db, tmp_path / "rel")
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "x").write_text("x")
    with pytest.raises(open_data.ReleaseRefused, match="not empty"):
        open_data.release(test_db, tmp_path / "full", min_participants=1)


def test_withdrawing_before_a_release_excludes_the_learner(cohort, test_db, tmp_path):
    learners, _, _ = cohort
    _consent(learners[1], share_data=False)
    assert open_data.release(test_db, tmp_path / "rel")["participants"] == 5


def test_cli_release(cohort, test_db, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=test_db.get_bind()))
    assert cli.main(["release", "--out", str(tmp_path / "rel")]) == 0
    assert "6 participants" in capsys.readouterr().out
    assert cli.main(["release", "--out", str(tmp_path / "rel")]) == 2  # not empty now


def test_release_feeds_the_reproduction_notebook(cohort, test_db, tmp_path):
    """The released windows.csv runs through ml/reproduce.py unchanged."""
    for mod in ("sklearn", "pandas", "yaml", "joblib"):
        pytest.importorskip(mod)  # the ML stack (ml/requirements.txt) is not a backend dependency
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ml"))
    import reproduce

    open_data.release(test_db, tmp_path / "rel")
    out = reproduce.main([str(tmp_path / "rel"), "--n-boot", "10"])
    assert out["summary"]["participants"] == 6 and out["summary"]["source"] == "real"
    assert out["scheme"] == "leave_one_participant_out" and len(out["models"]) == 3
