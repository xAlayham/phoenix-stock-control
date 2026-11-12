"""Manage users from the command line. There is no sign-up page: an admin with
access to the server creates every account.

    python -m app.users create USERNAME --name "Display name" [--role admin]
    python -m app.users set-password USERNAME
    python -m app.users deactivate USERNAME
    python -m app.users activate USERNAME
    python -m app.users list

Passwords are asked for interactively, never passed as arguments (those end up
in the shell history). Changing a password or deactivating logs the user out
everywhere. Unlike the seed script, this also works in production.
"""

import argparse
import sys
from collections.abc import Callable
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.errors import AppError
from app.models import User
from app.permissions import ADMIN_ROLE
from app.services import auth


def ask_password(prompt: Callable[[str], str] = getpass) -> str:
    password = prompt("Password: ")
    if prompt("Repeat password: ") != password:
        raise auth.UserError("The passwords don't match")
    return password


def run(session: Session, args: argparse.Namespace, prompt: Callable[[str], str]) -> str:
    """Do the command; returns what to print. Commits."""
    if args.command == "list":
        users = session.scalars(select(User).order_by(User.username)).all()
        lines = [
            f"{user.username}\t{user.display_name}\t{user.role.name}"
            f"\t{'active' if user.is_active else 'inactive'}"
            for user in users
        ]
        return "\n".join(lines) or "No users yet."

    if args.command == "create":
        user = auth.create_user(session, args.username, args.name, ask_password(prompt), args.role)
        message = f"Created {user.username} ({user.role.name})."
    else:
        user = auth.get_user(session, args.username)
        if args.command == "set-password":
            auth.set_password(session, user, ask_password(prompt))
            message = f"Changed the password of {user.username} and logged them out everywhere."
        else:
            active = args.command == "activate"
            auth.set_active(session, user, active)
            message = f"{'Activated' if active else 'Deactivated'} {user.username}."
    session.commit()
    return message


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Manage users.")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="add a user")
    create.add_argument("username")
    create.add_argument("--name", required=True, help="name shown in the app")
    create.add_argument("--role", default=ADMIN_ROLE)
    for command in ("set-password", "deactivate", "activate"):
        commands.add_parser(command).add_argument("username")
    commands.add_parser("list")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, prompt: Callable[[str], str] = getpass) -> int:
    args = parse(argv)
    with SessionLocal() as session:
        try:
            print(run(session, args, prompt))
        except auth.UserError as exc:
            print(exc, file=sys.stderr)
            return 1
        except AppError as exc:  # e.g. a password that is too short
            print(exc.message, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
