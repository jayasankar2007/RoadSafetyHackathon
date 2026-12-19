
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.users.models import Role, User, UserRole


def authenticate_user(
    db: Session, email: str, password: str
) -> tuple[User, list[str]] | None:
    normalized_email = email.strip().lower()

    user = db.scalar(
        select(User).where(User.email == normalized_email)
    )

    if not user or not user.is_active:
        return None

    if not verify_password(password, user.password_hash):
        return None

    role_names = db.scalars(
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user.id)
    ).all()

    return user, list(role_names)


def get_user_roles(db: Session, user_id) -> list[str]:
    return list(
        db.scalars(
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id)
        ).all()
    )
