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

``set-role`` creates the first admin; after that, admins can grant roles with
PUT /admin/users/{id}/role. ``purge`` enforces the data-retention period promised
in the consent form and IRB protocol (docs/study/irb_protocol.md): every learner
account with no activity for that many days is deleted with all its data, exactly
as if the learner had deleted it. Researcher and admin accounts are never purged.
"""

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from . import crud, models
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
    return 1


if __name__ == "__main__":
    sys.exit(main())
