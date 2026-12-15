"""Management commands.

    python -m app.cli set-role you@example.com admin
    python -m app.cli purge --inactive-days 365          # list what would be deleted
    python -m app.cli purge --inactive-days 365 --yes    # delete it

``set-role`` creates the first admin; after that, admins can grant roles with
PUT /admin/users/{id}/role. ``purge`` enforces the data-retention period promised
in the consent form and IRB protocol (docs/study/irb_protocol.md): every learner
account with no activity for that many days is deleted with all its data, exactly
as if the learner had deleted it. Researcher and admin accounts are never purged.
"""

import argparse
import sys
from datetime import UTC, datetime

from sqlalchemy import func, select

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("set-role", help="set a user's role")
    p.add_argument("email")
    p.add_argument("role", choices=ROLES)
    q = sub.add_parser("purge", help="delete learner accounts inactive for longer than the retention period")
    q.add_argument("--inactive-days", type=int, required=True)
    q.add_argument("--yes", action="store_true", help="really delete (default: dry run)")
    args = parser.parse_args(argv)
    if args.cmd == "set-role":
        return set_role(args.email, args.role)
    if args.cmd == "purge":
        return purge(args.inactive_days, args.yes)
    return 1


if __name__ == "__main__":
    sys.exit(main())
