"""Admin commands.  From backend/:

    python -m app.cli init-db
    python -m app.cli create-user --role admin --email admin@mediscan.local --name "Admin"
"""
import argparse
import getpass
import sys

from sqlalchemy import select

from .db import init_db, new_session
from .models import Role, User
from .security import hash_password


def create_user(email: str, name: str, role: Role, password: str, patient_id: int | None = None) -> User:
    with new_session() as db:
        if db.scalar(select(User.id).where(User.email == email.lower())):
            sys.exit(f"user {email} already exists")
        user = User(email=email.lower(), full_name=name, role=role, patient_id=patient_id,
                    password_hash=hash_password(password))
        db.add(user)
        db.commit()
        return user


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="create tables")
    cu = sub.add_parser("create-user", help="create a login (prompts for the password)")
    cu.add_argument("--email", required=True)
    cu.add_argument("--name", required=True)
    cu.add_argument("--role", choices=[r.value for r in Role], default="admin")
    cu.add_argument("--patient-id", type=int, help="for --role patient")
    args = p.parse_args(argv)

    init_db()
    if args.cmd == "create-user":
        password = getpass.getpass("Password (8-64 chars): ")
        if not 8 <= len(password) <= 64:
            sys.exit("password must be 8-64 characters")
        user = create_user(args.email, args.name, Role(args.role), password, args.patient_id)
        print(f"created {user.role.value} {user.email} (id {user.id})")


if __name__ == "__main__":
    main()
