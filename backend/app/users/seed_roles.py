from sqlalchemy import select

from app.database.connection import SessionLocal
from app.users.models import Role


DEFAULT_ROLES = {
    "duty_doctor": "Doctor initiating a referral",
    "neurosurgeon": "Specialist reviewing clinical consultations",
    "receiving_hospital": "Hospital receiving referrals",
    "district_coordinator": "District-level referral coordinator",
    "admin": "System administration",
}


def seed_roles():
    with SessionLocal() as db:
        for role_name, description in DEFAULT_ROLES.items():
            existing = db.scalar(
                select(Role).where(Role.name == role_name)
            )

            if existing is None:
                db.add(
                    Role(
                        name=role_name,
                        description=description,
                    )
                )

        db.commit()


if __name__ == "__main__":
    seed_roles()
    print("SYSTEM ROLES SEEDED SUCCESSFULLY")