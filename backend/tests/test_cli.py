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


def test_experiment_commands_create_list_stop_and_export(test_db, monkeypatch, capsys, tmp_path, make_client):
    import json
    from pathlib import Path

    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=test_db.get_bind()))
    config = Path(__file__).resolve().parents[2] / "docs" / "study" / "configs" / "two_arm.json"
    assert cli.main(["experiment-create", "--name", "pilot-test", "--config", str(config)]) == 0
    out = capsys.readouterr().out
    exp_id = out.split()[1]
    exp = test_db.get(models.Experiment, exp_id)
    assert exp is not None and exp.active and exp.config["study"]["learning_minutes"] == 30

    assert cli.main(["experiments"]) == 0
    listed = capsys.readouterr().out
    assert "pilot-test\tactive\tstudy\t0 participants" in listed

    csv_path = tmp_path / "p.csv"
    assert cli.main(["export-participants", exp_id, "--out", str(csv_path)]) == 0
    header = csv_path.read_text().splitlines()[0]
    assert "email" not in header and header.split(",")[0]

    assert cli.main(["experiment-active", exp_id, "off"]) == 0
    test_db.expire_all()
    assert test_db.get(models.Experiment, exp_id).active is False
    assert cli.main(["experiment-active", "nope", "on"]) == 1
    assert cli.main(["export-participants", "nope", "--out", str(csv_path)]) == 1

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"variants": {"only": {}}}))
    assert cli.main(["experiment-create", "--name", "x", "--config", str(bad)]) == 1
    assert "invalid config" in capsys.readouterr().err
    assert cli.main(["experiment-create", "--name", "x", "--config", str(tmp_path / "missing.json")]) == 1


def test_staff_lists_only_researchers_and_admins(test_db, monkeypatch, capsys, make_client):
    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=test_db.get_bind()))
    learner, researcher = make_client("student"), make_client("researcher")
    assert cli.main(["staff"]) == 0
    out = capsys.readouterr().out
    assert f"researcher\t{researcher.user.email}" in out
    assert learner.user.email not in out


def test_experiment_create_from_stdin_and_export_to_stdout(test_db, monkeypatch, capsys):
    import io
    from pathlib import Path

    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=test_db.get_bind()))
    config = Path(__file__).resolve().parents[2] / "docs" / "study" / "configs" / "two_arm.json"
    monkeypatch.setattr("sys.stdin", io.StringIO(config.read_text()))
    assert cli.main(["experiment-create", "--name", "from-stdin", "--config", "-"]) == 0
    exp_id = capsys.readouterr().out.split()[1]
    assert cli.main(["export-participants", exp_id, "--out", "-"]) == 0
    captured = capsys.readouterr()
    assert captured.out.splitlines()[0].startswith("participant")
    assert "wrote 0 participant(s) to stdout" in captured.err


def test_every_documented_study_config_is_valid():
    import json
    from pathlib import Path

    from app.experiments import ExperimentConfig

    configs = sorted((Path(__file__).resolve().parents[2] / "docs" / "study" / "configs").glob("*.json"))
    assert configs
    for path in configs:
        ExperimentConfig.model_validate(json.loads(path.read_text()))
