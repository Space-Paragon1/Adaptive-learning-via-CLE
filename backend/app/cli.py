"""Management commands.

    python -m app.cli set-role you@example.com admin

Use this to create the first admin; after that, admins can grant roles with
PUT /admin/users/{id}/role.
"""

import argparse
import sys

from sqlalchemy import select

from . import models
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("set-role", help="set a user's role")
    p.add_argument("email")
    p.add_argument("role", choices=ROLES)
    args = parser.parse_args(argv)
    if args.cmd == "set-role":
        return set_role(args.email, args.role)
    return 1


if __name__ == "__main__":
    sys.exit(main())
