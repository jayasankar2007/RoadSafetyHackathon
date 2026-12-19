"""Load SYNTHETIC demo data: one district, four demo hospitals, staff, roster.

    python -m app.demo.seed_demo            # add demo data if missing
    python -m app.demo.seed_demo --reset    # wipe ALL data first (demo only!)

Hospitals are labelled "Demo" and placed at approximate town-centre
coordinates; they are not real hospital records. Every account uses the
password in DEMO_PASSWORD (default Demo@1234). To receive real Telegram
alerts, set DEMO_TELEGRAM_CHAT_ID in .env before seeding.
"""

import os
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text

from app.consultations.models import OnCallRoster
from app.core.security import hash_password
from app.database.connection import SessionLocal
from app.decision_support.seed_rules import seed_rules
from app.organizations.models import District, Hospital, HospitalMembership
from app.users.models import Role, User, UserRole
from app.users.seed_roles import DEFAULT_ROLES

PASSWORD = os.getenv("DEMO_PASSWORD", "Demo@1234")
TELEGRAM_CHAT_ID = os.getenv("DEMO_TELEGRAM_CHAT_ID") or None

HOSPITALS = [
    # code, name, lat, lon, neurosurgeon hub, CT, theatre, ICU beds
    ("DEMO-SPB", "Demo Taluk Hospital, Sriperumbudur", 12.967, 79.947,
     False, False, False, 0),
    ("DEMO-KPM", "Demo District HQ Hospital, Kancheepuram", 12.834, 79.703,
     False, True, True, 1),
    ("DEMO-CGL", "Demo Medical College Hospital, Chengalpattu", 12.692, 79.977,
     True, True, True, 2),
    ("DEMO-CHN", "Demo Tertiary Trauma Hub, Chennai", 13.080, 80.275,
     True, True, True, 4),
]

USERS = [
    # email, name, role, hospital code, telegram
    ("doctor@demo.ror", "Dr Priya (Duty Doctor)", "duty_doctor", "DEMO-SPB", False),
    ("doctor2@demo.ror", "Dr Arun (Duty Doctor)", "duty_doctor", "DEMO-KPM", False),
    ("neuro1@demo.ror", "Dr Meena (Neurosurgeon)", "neurosurgeon", "DEMO-CGL", True),
    ("neuro2@demo.ror", "Dr Karthik (Neurosurgeon)", "neurosurgeon", "DEMO-CHN", True),
    ("neuro3@demo.ror", "Dr Lakshmi (Neurosurgeon)", "neurosurgeon", "DEMO-CHN", True),
    ("hub1@demo.ror", "Chengalpattu Emergency Desk", "receiving_hospital", "DEMO-CGL", False),
    ("hub2@demo.ror", "Chennai Trauma Desk", "receiving_hospital", "DEMO-CHN", False),
    ("coordinator@demo.ror", "District Coordinator", "district_coordinator", None, False),
    ("admin@demo.ror", "System Admin", "admin", None, False),
]

TABLES = ("audit_logs, notifications, referrals, retained_watches, consultations, on_call_roster, "
          "decision_evaluations, clinical_observations, clinical_cases, patients, "
          "hospital_memberships, district_memberships, hospitals, districts, "
          "sync_operations, user_roles, users")


def main(reset: bool) -> None:
    with SessionLocal() as db:
        if reset:
            db.execute(text(f"TRUNCATE {TABLES} CASCADE"))
            db.commit()

        roles = {}
        for name, description in DEFAULT_ROLES.items():
            role = db.scalar(select(Role).where(Role.name == name))
            if role is None:
                role = Role(name=name, description=description)
                db.add(role)
                db.flush()
            roles[name] = role

        district = db.scalar(select(District).where(District.code == "DEMO-KPM-D"))
        if district is None:
            district = District(name="Demo Kancheepuram District",
                                code="DEMO-KPM-D", state="Tamil Nadu")
            db.add(district)
            db.flush()

        hospitals = {}
        for code, name, lat, lon, hub, ct, ot, icu in HOSPITALS:
            h = db.scalar(select(Hospital).where(Hospital.code == code))
            if h is None:
                h = Hospital(district_id=district.id, code=code, name=name,
                             address=f"{name} (synthetic demo record)",
                             hospital_type="tertiary" if hub else "secondary",
                             has_neurosurgeon=hub, latitude=lat, longitude=lon,
                             ct_available=ct, ot_available=ot,
                             icu_beds_available=icu,
                             capacity_updated_at=datetime.now(timezone.utc))
                db.add(h)
                db.flush()
            hospitals[code] = h

        now = datetime.now(timezone.utc)
        for email, name, role, code, telegram in USERS:
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(email=email, full_name=name,
                            password_hash=hash_password(PASSWORD))
                db.add(user)
                db.flush()
                db.add(UserRole(user_id=user.id, role_id=roles[role].id))
                if code:
                    db.add(HospitalMembership(user_id=user.id,
                                              hospital_id=hospitals[code].id,
                                              is_primary=True))
            if telegram and TELEGRAM_CHAT_ID:
                user.telegram_chat_id = TELEGRAM_CHAT_ID
            if role == "neurosurgeon":
                has_shift = db.scalar(select(OnCallRoster).where(
                    OnCallRoster.user_id == user.id,
                    OnCallRoster.ends_at > now))
                if has_shift is None:
                    db.add(OnCallRoster(user_id=user.id,
                                        hospital_id=hospitals[code].id,
                                        starts_at=now - timedelta(hours=1),
                                        ends_at=now + timedelta(days=7)))
        db.commit()
    seed_rules()

    print("Demo data ready (synthetic). Sign in with password:", PASSWORD)
    for email, name, role, code, _ in USERS:
        print(f"  {role:<21} {email:<22} {name}")


if __name__ == "__main__":
    main(reset="--reset" in sys.argv)
