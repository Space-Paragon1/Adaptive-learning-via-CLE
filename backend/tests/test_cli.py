"""Management commands (app/cli.py)."""

from datetime import UTC, datetime

from sqlalchemy.orm import sessionmaker

from app import cli, models

DAY = 86_400_000


def _now_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


def test_purge_deletes_only_inactive_learners_and_only_with_yes(make_client, test_db, monkeypatch, capsys):
    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=test_db.get_bind()))
    old, recent, staff = make_client("student"), make_client("student"), make_client("researcher")
    for c, sid in ((old, "old-s"), (recent, "recent-s"), (staff, "staff-s")):
        c.post("/sessions", json={"session_id": sid, "consent_telemetry": True, "consent_webcam": False})
    test_db.commit()
    old_id, recent_id, staff_id = old.user.id, recent.user.id, staff.user.id
    later = _now_ms() + 400 * DAY
    # The recent learner was active a day before "later": move their session forward.
    test_db.get(models.Session, "recent-s").created_at = datetime.fromtimestamp((later - DAY) / 1000, UTC)
    test_db.commit()

    assert cli.purge(365, yes=False, now_ms=later) == 0
    assert "1 learner account(s)" in capsys.readouterr().out
    assert test_db.get(models.User, old_id) is not None  # dry run

    assert cli.purge(365, yes=True, now_ms=later) == 0
    test_db.expire_all()
    assert test_db.get(models.User, old_id) is None
    assert test_db.get(models.Session, "old-s") is None
    assert test_db.get(models.User, recent_id) is not None
    assert test_db.get(models.User, staff_id) is not None  # staff are never purged
    assert cli.purge(0, yes=True) == 2
