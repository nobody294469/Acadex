"""Administrator-assisted password recovery CLI for Acadex invite-only beta.

Self-service email password reset is unavailable in zero-cost hosted beta.
An administrator must verify the student's identity out-of-band before resetting
their password via this script.

Usage (from backend/ with ACADEX_ENV_FILE pointing to protected env file):
    python -m scripts.recover_student_password --student-email student@example.com
"""

import argparse
import getpass
import secrets
from datetime import datetime, timezone
from sqlmodel import Session, select

from app.core.database import engine
from app.core.security import hash_password, verify_password
from app.models.hosted import AdminAuditLog
from app.models.student import Student


def recover_student_password(
    admin_email: str,
    student_email: str,
    admin_password: str | None = None,
    verified_out_of_band: bool = False,
) -> str:
    clean_admin = admin_email.strip().lower()
    clean_student = student_email.strip().lower()

    with Session(engine) as session:
        admin = session.exec(select(Student).where(Student.email == clean_admin)).first()
        if not admin or not admin.is_admin or admin.is_suspended:
            raise PermissionError("Valid active administrator account is required.")

        raw_admin_pw = admin_password or getpass.getpass(f"Administrator password for {clean_admin}: ")
        if not verify_password(raw_admin_pw, admin.hashed_password):
            raise PermissionError("Administrator password verification failed.")

        student = session.exec(select(Student).where(Student.email == clean_student)).first()
        if not student:
            raise ValueError(f"Student account '{clean_student}' not found.")

        if not verified_out_of_band:
            confirm = input(f"Confirm out-of-band identity verification completed for {clean_student} [y/N]: ").strip().lower()
            if confirm != "y":
                raise RuntimeError("Aborted: out-of-band identity verification not confirmed.")

        temp_password = f"Acx-{secrets.token_urlsafe(12)}"
        student.hashed_password = hash_password(temp_password)
        session.add(student)
        session.add(
            AdminAuditLog(
                admin_student_id=admin.id,
                action="password_recovery",
                target_type="student",
                target_id=str(student.id),
                detail="Admin-assisted password reset after out-of-band identity verification",
                created_at=datetime.now(timezone.utc),
            )
        )
        session.commit()
        return temp_password


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Admin-assisted password recovery for Acadex.")
    parser.add_argument("--admin-email", required=True, help="Existing administrator email")
    parser.add_argument("--student-email", required=True, help="Student email to recover")
    args = parser.parse_args()
    pw = recover_student_password(admin_email=args.admin_email, student_email=args.student_email)
    print(f"PASSWORD_RESET_COMPLETE for {args.student_email.strip().lower()}")
    print(f"ONE_TIME_TEMPORARY_PASSWORD={pw}")
    print("Share this temporary password out-of-band and advise the student not to reuse it.")
