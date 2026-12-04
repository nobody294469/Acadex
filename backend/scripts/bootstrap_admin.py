"""Secure first-administrator bootstrap CLI for Acadex hosted_beta.

Usage (from backend/ with ACADEX_ENV_FILE pointing to protected env file):
    python -m scripts.bootstrap_admin --email admin@example.com --name "Acadex Admin"

Reads password from ACADEX_ADMIN_PASSWORD env var or prompts interactively via getpass.
Never enables unrestricted registration and never logs or prints passwords.
"""

import argparse
import getpass
import os
import secrets
from datetime import datetime, timedelta, timezone
from sqlmodel import Session, select

from app.core.database import engine
from app.core.security import hash_password
from app.models.hosted import HostedRuntimeConfig, InviteCode
from app.models.student import Student


def bootstrap_admin(email: str, full_name: str, password: str | None = None, create_invite: bool = False) -> None:
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise ValueError("Valid administrator email is required.")

    with Session(engine) as session:
        existing = session.exec(select(Student).where(Student.email == clean_email)).first()
        if existing:
            existing.is_admin = True
            existing.age_verified_18_plus = True
            existing.is_suspended = False
            session.add(existing)
            session.commit()
            print(f"PROMOTED_EXISTING_ADMIN: id={existing.id} email={existing.email}")
            admin_id = existing.id
        else:
            raw_pw = password or os.environ.get("ACADEX_ADMIN_PASSWORD") or getpass.getpass("Admin password (min 12 chars): ")
            if len(raw_pw) < 12:
                raise ValueError("Administrator password must be at least 12 characters.")
            admin = Student(
                email=clean_email,
                full_name=full_name.strip() or "Acadex Administrator",
                hashed_password=hash_password(raw_pw),
                is_admin=True,
                age_verified_18_plus=True,
            )
            session.add(admin)
            session.commit()
            session.refresh(admin)
            print(f"CREATED_ADMIN: id={admin.id} email={admin.email}")
            admin_id = admin.id

        # Ensure HostedRuntimeConfig exists with safe defaults (registration & shared AI disabled)
        rt = session.get(HostedRuntimeConfig, 1)
        if not rt:
            rt = HostedRuntimeConfig(
                id=1,
                registration_enabled=False,
                shared_ai_enabled=False,
                uploads_enabled=True,
                updated_at=datetime.now(timezone.utc),
                updated_by_student_id=admin_id,
            )
            session.add(rt)
            session.commit()

        if create_invite:
            code = f"ACX-{secrets.token_urlsafe(6).upper()}"
            inv = InviteCode(
                code=code,
                created_by_student_id=admin_id,
                max_uses=1,
                expires_at=datetime.now(timezone.utc) + timedelta(days=7),
                note="Bootstrap single-use invite",
            )
            session.add(inv)
            session.commit()
            print(f"BOOTSTRAP_INVITE_CODE={code}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Bootstrap first Acadex hosted_beta administrator.")
    parser.add_argument("--email", default=os.environ.get("ACADEX_ADMIN_EMAIL", ""), help="Administrator email")
    parser.add_argument("--name", default=os.environ.get("ACADEX_ADMIN_NAME", "Acadex Admin"), help="Administrator full name")
    parser.add_argument("--create-invite", action="store_true", help="Also generate one single-use invite code")
    args = parser.parse_args()
    if not args.email:
        args.email = input("Admin email: ").strip()
    bootstrap_admin(email=args.email, full_name=args.name, create_invite=args.create_invite)
