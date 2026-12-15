"""Management commands.

    python -m app.cli set-role you@example.com admin
    python -m app.cli purge --inactive-days 365          # list what would be deleted
    python -m app.cli purge --inactive-days 365 --yes    # delete it
    python -m app.cli release --out release/              # open dataset (app/open_data.py)
    python -m app.cli lti-keygen --out keys/lti.pem        # the tool's key (LTI_PRIVATE_KEY_PATH)
    python -m app.cli lti-add-platform --name Canvas --issuer https://canvas.instructure.com \
        --client-id 1000000000001 --deployment-id 1:abc \
        --auth-login-url https://sso.canvaslms.com/api/lti/authorize_redirect \
        --jwks-url https://sso.canvaslms.com/api/lti/security/jwks
    python -m app.cli lti-platforms                        # list registered platforms
    python -m app.cli staff                                # who has the researcher/admin role
    python -m app.cli experiment-create --name pilot-2027-01 --config docs/study/configs/two_arm.json
    python -m app.cli experiments                          # id, name, active, participants
    python -m app.cli experiment-active <id> off           # stop (or start: on) an experiment
    python -m app.cli export-participants <id> --out participants.csv
    python -m app.cli instruments --out instruments.md [--answers]   # printable tests and questionnaires
  (--config - reads stdin and --out - writes stdout, for use through `docker compose exec -T`)

``set-role`` creates the first admin; after that, admins can grant roles with
PUT /admin/users/{id}/role. ``purge`` enforces the data-retention period promised
in the consent form and IRB protocol (docs/study/irb_protocol.md): every learner
account with no activity for that many days is deleted with all its data, exactly
as if the learner had deleted it. Researcher and admin accounts are never purged.
"""

import argparse
import csv
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from . import crud, experiments, models, study
from .auth import ROLES
from .db import SessionLocal


def set_role(email: str, role: str) -> int:
    if role not in ROLES:
        print(f"role must be one of {', '.join(ROLES)}", file=sys.stderr)
        return 2
    with SessionLocal() as db:
        user = db.execute(select(models.User).where(models.User.email == email)).scalar_one_or_none()
        if user is None:
            print(f"no user with email {email}; register first", file=sys.stderr)
            return 1
        user.role = role
        db.commit()
    print(f"{email} is now {role}")
    return 0


def inactive_learners(db, cutoff_ms: int) -> list[models.User]:
    """Learners whose latest activity (account, session or event) is before ``cutoff_ms``."""
    S, E = models.Session, models.Event
    last_event = dict(db.execute(select(S.user_id, func.max(E.ts_ms)).join(E, E.session_id == S.id)
                                 .group_by(S.user_id)).all())
    last_session = dict(db.execute(select(S.user_id, func.max(S.created_at)).group_by(S.user_id)).all())

    def ms(dt: datetime | None) -> int:
        return 0 if dt is None else int(dt.replace(tzinfo=dt.tzinfo or UTC).timestamp() * 1000)

    out = []
    for u in db.execute(select(models.User).where(models.User.role == "student")).scalars():
        last = max(ms(u.created_at), ms(last_session.get(u.id)), last_event.get(u.id) or 0)
        if last < cutoff_ms:
            out.append(u)
    return out


def purge(inactive_days: int, yes: bool, now_ms: int | None = None) -> int:
    if inactive_days < 1:
        print("--inactive-days must be at least 1", file=sys.stderr)
        return 2
    now_ms = now_ms if now_ms is not None else int(datetime.now(UTC).timestamp() * 1000)
    with SessionLocal() as db:
        users = inactive_learners(db, now_ms - inactive_days * 86_400_000)
        print(f"{len(users)} learner account(s) inactive for more than {inactive_days} days")
        if not yes:
            print("dry run: nothing deleted (add --yes to delete)")
            return 0
        for u in users:
            crud.delete_user_data(db, u.id, include_account=True)
        db.commit()
        print(f"deleted {len(users)} account(s) and their data")
    return 0


def release(out: str, min_participants: int) -> int:
    """Write the open research dataset (app/open_data.py) to ``out``."""
    from . import open_data

    with SessionLocal() as db:
        try:
            m = open_data.release(db, out, min_participants=min_participants)
        except open_data.ReleaseRefused as e:
            print(f"release refused: {e}", file=sys.stderr)
            return 2
    print(f"wrote {m['participants']} participants, {m['sessions']} sessions to {out}")
    for name, f in m["files"].items():
        print(f"  {name}: {f['rows']} rows")
    return 0


def lti_add_platform(args) -> int:
    from . import lti

    with SessionLocal() as db:
        try:
            p = lti.add_platform(db, name=args.name, issuer=args.issuer, client_id=args.client_id,
                                 deployment_ids=args.deployment_id, auth_login_url=args.auth_login_url,
                                 jwks_url=args.jwks_url)
            db.commit()
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 2
        except IntegrityError:
            print(f"{args.issuer} with client id {args.client_id} is already registered", file=sys.stderr)
            return 1
        print(f"registered platform {p.id}: {p.name}")
    return 0


def lti_platforms() -> int:
    with SessionLocal() as db:
        for p in db.execute(select(models.LtiPlatform).order_by(models.LtiPlatform.id)).scalars():
            print(f"{p.id}\t{p.name}\t{p.issuer}\tclient {p.client_id}\tdeployments {', '.join(p.deployment_ids)}")
    return 0


def lti_keygen(out: str) -> int:
    from . import lti

    try:
        lti.generate_key(Path(out))
    except FileExistsError as e:
        print(str(e), file=sys.stderr)
        return 1
    print(f"wrote {out}; set LTI_PRIVATE_KEY_PATH={out}")
    return 0


def staff() -> int:
    """Every researcher and admin account: the list the IRB application asks for."""
    with SessionLocal() as db:
        rows = db.execute(select(models.User).where(models.User.role.in_(("researcher", "admin")))
                          .order_by(models.User.role, models.User.email)).scalars().all()
        for u in rows:
            print(f"{u.role}\t{u.email}")
        if not rows:
            print("no researcher or admin accounts")
    return 0


def experiment_create(name: str, config_path: str) -> int:
    """Create an active experiment from a JSON config (the same check as POST /experiments)."""
    try:
        text = sys.stdin.read() if config_path == "-" else Path(config_path).read_text()
        raw = json.loads(text)
        config = experiments.ExperimentConfig.model_validate(raw)
    except (OSError, json.JSONDecodeError) as e:
        print(f"cannot read {config_path}: {e}", file=sys.stderr)
        return 1
    except ValidationError as e:
        err = e.errors()[0]
        print(f"invalid config at {'.'.join(map(str, err['loc'])) or '(top)'}: {err['msg']}", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        exp = crud.create_experiment(db, name, config.model_dump())
        db.commit()
        print(f"created {exp.id}\t{name}\tactive")
        others = db.execute(select(models.Experiment.name).where(
            models.Experiment.active.is_(True), models.Experiment.id != exp.id)).scalars().all()
    if others:
        # active_experiment() uses the newest one; the others stay active but unused.
        print(f"note: also active, but not used while this one is: {', '.join(others)}")
    return 0


def list_experiments() -> int:
    with SessionLocal() as db:
        A = models.ExperimentAssignment
        counts: dict[str, int] = {e: n for e, n in db.execute(
            select(A.experiment_id, func.count(A.id)).where(A.user_id.is_not(None)).group_by(A.experiment_id)
        ).all()}
        rows = db.execute(select(models.Experiment).order_by(models.Experiment.created_at.desc())).scalars().all()
        for e in rows:
            kind = "study" if (e.config or {}).get("study") else "a/b"
            state = "active" if e.active else "stopped"
            print(f"{e.id}\t{e.name}\t{state}\t{kind}\t{counts.get(e.id, 0)} participants")
        if not rows:
            print("no experiments")
    return 0


def experiment_active(experiment_id: str, on: bool) -> int:
    with SessionLocal() as db:
        exp = db.get(models.Experiment, experiment_id)
        if exp is None:
            print(f"no experiment {experiment_id}", file=sys.stderr)
            return 1
        exp.active = on
        db.commit()
        print(f"{exp.name} is now {'active' if on else 'stopped'}")
    return 0


def export_participants(experiment_id: str, out: str) -> int:
    """The de-identified per-participant file (GET /experiments/{id}/participants.csv)."""
    with SessionLocal() as db:
        if db.get(models.Experiment, experiment_id) is None:
            print(f"no experiment {experiment_id}", file=sys.stderr)
            return 1
        rows = study.participant_rows(db, experiment_id)

    def write(f) -> None:
        w = csv.DictWriter(f, fieldnames=study.PARTICIPANT_COLUMNS)
        w.writeheader()
        w.writerows(rows)

    if out == "-":  # stdout, e.g. through `docker compose exec -T ... > participants.csv`
        write(sys.stdout)
    else:
        with open(out, "w", newline="") as f:
            write(f)
    print(f"wrote {len(rows)} participant(s) to {'stdout' if out == '-' else out}", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("set-role", help="set a user's role")
    p.add_argument("email")
    p.add_argument("role", choices=ROLES)
    q = sub.add_parser("purge", help="delete learner accounts inactive for longer than the retention period")
    q.add_argument("--inactive-days", type=int, required=True)
    q.add_argument("--yes", action="store_true", help="really delete (default: dry run)")
    r = sub.add_parser("release", help="write the de-identified open dataset (opted-in learners only)")
    r.add_argument("--out", required=True, help="empty output directory")
    r.add_argument("--min-participants", type=int, default=5)
    k = sub.add_parser("lti-keygen", help="create the tool's RSA key for LTI 1.3")
    k.add_argument("--out", required=True)
    a = sub.add_parser("lti-add-platform", help="register an LMS as an LTI 1.3 platform")
    a.add_argument("--name", required=True)
    a.add_argument("--issuer", required=True)
    a.add_argument("--client-id", required=True)
    a.add_argument("--deployment-id", required=True, action="append", help="repeat for several")
    a.add_argument("--auth-login-url", required=True)
    a.add_argument("--jwks-url", required=True)
    sub.add_parser("lti-platforms", help="list registered LTI platforms")
    sub.add_parser("staff", help="list researcher and admin accounts")
    ec = sub.add_parser("experiment-create", help="create an active experiment from a JSON config")
    ec.add_argument("--name", required=True)
    ec.add_argument("--config", required=True, help="JSON file, or - for stdin")
    sub.add_parser("experiments", help="list experiments")
    ea = sub.add_parser("experiment-active", help="start (on) or stop (off) an experiment")
    ea.add_argument("experiment_id")
    ea.add_argument("state", choices=("on", "off"))
    ex = sub.add_parser("export-participants", help="write the de-identified participants CSV")
    ex.add_argument("experiment_id")
    ex.add_argument("--out", required=True, help="CSV file, or - for stdout")
    ins = sub.add_parser("instruments", help="write every test and questionnaire as Markdown")
    ins.add_argument("--out", default="-", help="Markdown file, or - for stdout (default)")
    ins.add_argument("--answers", action="store_true", help="include the answer key")
    args = parser.parse_args(argv)
    if args.cmd == "set-role":
        return set_role(args.email, args.role)
    if args.cmd == "purge":
        return purge(args.inactive_days, args.yes)
    if args.cmd == "release":
        return release(args.out, args.min_participants)
    if args.cmd == "lti-keygen":
        return lti_keygen(args.out)
    if args.cmd == "lti-add-platform":
        return lti_add_platform(args)
    if args.cmd == "lti-platforms":
        return lti_platforms()
    if args.cmd == "staff":
        return staff()
    if args.cmd == "experiment-create":
        return experiment_create(args.name, args.config)
    if args.cmd == "experiments":
        return list_experiments()
    if args.cmd == "experiment-active":
        return experiment_active(args.experiment_id, args.state == "on")
    if args.cmd == "export-participants":
        return export_participants(args.experiment_id, args.out)
    if args.cmd == "instruments":
        from .study_instruments import printable

        text = printable(answers=args.answers)
        if args.out == "-":
            sys.stdout.write(text)
        else:
            Path(args.out).write_text(text)
            print(f"wrote {args.out}", file=sys.stderr)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
