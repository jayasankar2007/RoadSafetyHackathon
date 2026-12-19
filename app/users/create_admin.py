
from getpass import getpass

from sqlalchemy import select

from app.core.security import hash_password
from app.database.connection import SessionLocal
from app.users.models import Role, User, UserRole


def create_admin():
    with SessionLocal() as db:
        admin_role = db.scalar(
            select(Role).where(Role.name == "admin")
        )

        if admin_role is None:
            print("ERROR: Admin role not found. Seed roles first.")
            return

        existing_admin = db.scalar(
            select(User)
            .join(UserRole, UserRole.user_id == User.id)
            .where(UserRole.role_id == admin_role.id)
        )

        if existing_admin:
            print("An admin account already exists.")
            return

        full_name = input("Admin full name: ").strip()
        email = input("Admin email: ").strip().lower()

        if not full_name or not email or "@" not in email:
            print("Invalid name or email.")
            return

        existing_user = db.scalar(
            select(User).where(User.email == email)
        )

        if existing_user:
            print("This email is already registered.")
            return

        password = getpass("Create admin password (minimum 12 characters): ")
        confirm_password = getpass("Confirm password: ")

        if len(password) < 12:
            print("Password must contain at least 12 characters.")
            return

        if password != confirm_password:
            print("Passwords do not match.")
            return

        admin = User(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            is_active=True,
        )

        db.add(admin)
        db.flush()

        db.add(
            UserRole(
                user_id=admin.id,
                role_id=admin_role.id,
            )
        )

        db.commit()

        print("\nADMIN ACCOUNT CREATED SUCCESSFULLY.")
        print(f"Email: {email}")


if __name__ == "__main__":
    create_admin()
