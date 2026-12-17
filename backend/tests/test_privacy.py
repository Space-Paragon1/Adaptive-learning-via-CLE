"""Consent flow and data rights (export, deletion)."""

import pytest

from app import consent as consent_mod
from app import models
from app.consent import CONSENT_VERSION
from tests.events import ev


def _consent(c, **overrides):
    body = {"consent_version": CONSENT_VERSION, "age_confirmed": True, "participate": True,
            "telemetry": True, "webcam": True, **overrides}
    return c.post("/me/consent", json=body)


def _session(c, sid, telemetry=True, webcam=True):
    return c.post("/sessions", json={"session_id": sid, "consent_telemetry": telemetry, "consent_webcam": webcam})


def test_consent_text_names_both_webcam_choices():
    """The consent and privacy pages offer the webcam as two options; the text must describe both."""
    from pathlib import Path

    from app.consent import CONSENT_DOCUMENT
    body = next(s["body"] for s in CONSENT_DOCUMENT["sections"] if s["heading"].startswith("Webcam"))
    form = (Path(__file__).resolve().parents[2] / "frontend/src/components/ConsentForm.tsx").read_text()
    for option in ("Keep on this device", "Share with the study"):
        assert option in body
        assert option in form
    assert "default" in body


def test_consent_document_is_public(anon_client):
    doc = anon_client.get("/consent/document").json()
    assert doc["version"] == CONSENT_VERSION
    keys = {c["key"] for c in doc["choices"]}
    assert keys == {"age_confirmed", "participate", "telemetry", "webcam", "share_data"}
    # Every choice is stored on the consent record.
    from app import schemas
    assert keys <= set(schemas.ConsentIn.model_fields)
    share = next(c for c in doc["choices"] if c["key"] == "share_data")
    assert share["required"] is False


def test_open_data_sharing_is_opt_in(make_client, test_db):
    from app import models
    c = make_client("student")  # consents without choosing share_data
    rec = test_db.query(models.ConsentRecord).filter_by(user_id=c.user.id).one()
    assert rec.share_data is False
    assert c.get("/me/consent").json()["consent"]["share_data"] is False


def test_new_user_needs_consent(make_client):
    c = make_client("student", consent=False)
    state = c.get("/me/consent").json()
    assert state["needs_consent"] is True and state["consent"] is None


def test_no_session_without_consent(make_client):
    c = make_client("student", consent=False)
    r = _session(c, "s-no-consent")
    assert r.status_code == 403 and r.json()["detail"] == "consent_required"


def test_consent_then_session(make_client):
    c = make_client("student", consent=False)
    assert _consent(c, telemetry=True, webcam=False).status_code == 200
    r = _session(c, "s1", telemetry=True, webcam=True)
    assert r.status_code == 200
    # The session can't claim webcam consent the participant didn't give.
    assert r.json() == {"session_id": "s1", "consent_telemetry": True, "consent_webcam": False,
                        "webcam_on_device": False, "show_load": True, "ai_tutor": False}


def test_declining_to_participate_blocks_sessions(make_client):
    c = make_client("student", consent=False)
    assert _consent(c, participate=False, age_confirmed=False).status_code == 200
    assert c.get("/me/consent").json()["needs_consent"] is True
    assert _session(c, "s2").status_code == 403


def test_participation_requires_age(make_client):
    c = make_client("student", consent=False)
    assert _consent(c, age_confirmed=False).status_code == 400


def test_stale_document_version_rejected(make_client):
    c = make_client("student", consent=False)
    assert _consent(c, consent_version="1999-old").status_code == 409


def test_new_document_version_requires_reconsent(student_client, monkeypatch):
    assert student_client.get("/me/consent").json()["needs_consent"] is False
    monkeypatch.setattr(consent_mod, "CONSENT_VERSION", "2099-v2")
    import app.routers.privacy_router as pr
    monkeypatch.setattr(pr, "CONSENT_VERSION", "2099-v2")
    assert student_client.get("/me/consent").json()["needs_consent"] is True
    assert _session(student_client, "s-stale").status_code == 403


def test_withdrawing_webcam_stops_ingestion_immediately(student_client, test_db):
    _session(student_client, "cam")
    cam = {"session_id": "cam", "features": [{"ts_ms": 1}]}
    assert student_client.post("/webcam/batch", json=cam).status_code == 200
    _consent(student_client, webcam=False)
    assert student_client.post("/webcam/batch", json=cam).status_code == 403
    # Telemetry is untouched.
    ev = {"session_id": "cam", "events": [{"ts_ms": 1, "name": "x"}]}
    assert student_client.post("/events/batch", json=ev).status_code == 200


def test_withdrawing_telemetry_stops_events(student_client):
    _session(student_client, "tel")
    _consent(student_client, telemetry=False)
    ev = {"session_id": "tel", "events": [{"ts_ms": 1, "name": "x"}]}
    assert student_client.post("/events/batch", json=ev).status_code == 403


def test_consent_history_is_append_only(student_client, test_db):
    _consent(student_client, webcam=False)
    _consent(student_client, webcam=True)
    rows = test_db.query(models.ConsentRecord).filter_by(user_id=student_client.user.id).all()
    assert [r.webcam for r in rows] == [True, False, True]


def _seed_activity(c, sid="data-s"):
    _session(c, sid)
    c.post("/events/batch", json={"session_id": sid, "events": [ev("run_code", 5)]})
    c.post("/webcam/batch", json={"session_id": sid, "features": [{"ts_ms": 5, "blink_rate": 0.3}]})
    c.post("/labels/effort", json={"session_id": sid, "ts_ms": 5, "rating_1_7": 4})
    c.post("/problems/submit", json={"session_id": sid, "problem_id": "sum_two", "code": "x"})


def test_export_contains_everything(student_client):
    _seed_activity(student_client)
    r = student_client.get("/me/data")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["user"]["email"] == student_client.user.email
    assert "password_hash" not in data["user"]
    assert len(data["consent_records"]) == 1
    (s,) = data["sessions"]
    assert len(s["events"]) == 1 and len(s["webcam_features"]) == 1
    assert len(s["effort_labels"]) == 1 and len(s["submissions"]) == 1
    assert s["submissions"][0]["code"] == "x"


def test_export_excludes_other_users(make_client):
    a, b = make_client("student"), make_client("student")
    _seed_activity(a, "a-s")
    assert b.get("/me/data").json()["sessions"] == []


def test_delete_my_data_keeps_account(student_client, test_db):
    _seed_activity(student_client)
    r = student_client.delete("/me/data").json()
    assert r["deleted"]["events"] == 1 and r["deleted"]["sessions"] == 1
    assert test_db.query(models.Event).count() == 0
    assert test_db.query(models.Session).count() == 0
    assert student_client.get("/auth/me").status_code == 200  # account remains
    assert student_client.get("/me/data").json()["sessions"] == []


def test_delete_only_touches_own_data(make_client, test_db):
    a, b = make_client("student"), make_client("student")
    _seed_activity(a, "a-s")
    _seed_activity(b, "b-s")
    a.delete("/me/data")
    assert test_db.query(models.Session).one().id == "b-s"


def test_delete_account(student_client, test_db):
    uid = student_client.user.id
    _seed_activity(student_client)
    r = student_client.delete("/me/data?include_account=true")
    assert r.json()["account_deleted"] is True
    assert test_db.query(models.User).filter_by(id=uid).count() == 0
    assert test_db.query(models.ConsentRecord).count() == 0
    assert student_client.get("/auth/me").status_code == 401


def test_delete_removes_experiment_assignments(student_client, test_db):
    _session(student_client, "ab-s")
    test_db.add(models.Experiment(id="e", name="e", config={}))
    test_db.add(models.ExperimentAssignment(session_id="ab-s", experiment_id="e", variant="a"))
    test_db.commit()
    student_client.delete("/me/data")
    assert test_db.query(models.ExperimentAssignment).count() == 0


def test_admin_can_delete_on_request(admin_client, student_client, test_db):
    uid = student_client.user.id
    _seed_activity(student_client)
    r = admin_client.delete(f"/admin/users/{uid}/data?include_account=true")
    assert r.status_code == 200
    assert test_db.query(models.User).filter_by(id=uid).count() == 0


def test_researcher_cannot_delete_others(client, student_client):
    assert client.delete(f"/admin/users/{student_client.user.id}/data").status_code == 403


@pytest.mark.parametrize("path", ["/me/data", "/me/consent"])
def test_privacy_endpoints_need_login(anon_client, path):
    assert anon_client.get(path).status_code == 401
