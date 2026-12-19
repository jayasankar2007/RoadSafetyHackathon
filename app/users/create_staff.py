
from getpass import getpass

from sqlalchemy import select

from app.core.security import hash_password
from app.database.connection import SessionLocal
from app.users.models import User, Role, UserRole


ALLOWED_ROLES = {
    "duty_doctor",
    "neurosurgeon",
    "receiving_hospital",
    "district_coordinator",
}


def create_staff():
    with SessionLocal() as db:
        print("\n--- REFER-OR-RETAIN STAFF REGISTRATION ---")
        print("Available roles:")
        for role in sorted(ALLOWED_ROLES):
            print(f"- {role}")

        full_name = input("\nFull name: ").strip()
        email = input("Email: ").strip().lower()
        role_name = input("Role: ").strip().lower()

        if not full_name or not email or "@" not in email:
            print("Invalid name or email.")
            return

        if role_name not in ALLOWED_ROLES:
            print("Invalid staff role.")
            return

        if db.scalar(select(User).where(User.email == email)):
            print("An account with this email already exists.")
            return

        role = db.scalar(
            select(Role).where(Role.name == role_name)
        )

        if role is None:
            print("Selected role is not configured.")
            return

        password = getpass("Password (minimum 12 characters): ")
        confirmation = getpass("Confirm password: ")

        if len(password) < 12:
            print("Password must contain at least 12 characters.")
            return

        if password != confirmation:
            print("Passwords do not match.")
            return

        user = User(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            is_active=True,
        )

        db.add(user)
        db.flush()

        db.add(
            UserRole(
                user_id=user.id,
                role_id=role.id,
            )
        )

        db.commit()

        print("\nSTAFF ACCOUNT CREATED SUCCESSFULLY")
        print(f"Name: {full_name}")
        print(f"Email: {email}")
        print(f"Role: {role_name}")
        print(f"User ID: {user.id}")


if __name__ == "__main__":
    create_staff()
