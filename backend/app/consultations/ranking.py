"""Choose which on-call neurosurgeon to alert first.

Step 1 - eligibility: on shift now, marked available, under their active-case
limit, at a hospital within reach, and not already tried for this case.

Step 2 - ranking (higher score first):
    0.4 x travel   (patient's hospital -> surgeon's hospital; closer is better,
                    because a "transfer" decision sends the patient there)
    0.3 x capacity (CT working, theatre free, ICU beds at that hospital)
    0.2 x workload (fewer open consultations is better)
    0.1 x response (faster average past replies is better)
Ties go to whoever was alerted least recently, so the same surgeon is not
woken every night.

Travel time is a straight-line estimate (haversine x 1.3 road factor at
50 km/h ambulance average) when coordinates exist. It is an approximation, not live traffic.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.consultations.models import Consultation, OnCallRoster
from app.core.config import settings
from app.organizations.models import Hospital
from app.users.models import Role, User, UserRole

WEIGHTS = {"travel": 0.4, "capacity": 0.3, "workload": 0.2, "response": 0.1}
ROAD_FACTOR = 1.3
AVERAGE_SPEED_KMH = 50.0
UNKNOWN_TRAVEL_MINUTES = 60.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def estimate_travel_minutes(origin: Hospital, destination: Hospital) -> float:
    if origin.id == destination.id:
        return 0.0
    if None in (origin.latitude, origin.longitude,
                destination.latitude, destination.longitude):
        return UNKNOWN_TRAVEL_MINUTES
    km = haversine_km(origin.latitude, origin.longitude,
                      destination.latitude, destination.longitude)
    return km * ROAD_FACTOR / AVERAGE_SPEED_KMH * 60


def capacity_score(hospital: Hospital) -> float:
    """0..1 from CT, theatre and ICU beds (beds capped at 3)."""
    beds = min(max(hospital.icu_beds_available, 0), 3) / 3
    return (0.4 * float(hospital.ct_available)
            + 0.4 * float(hospital.ot_available)
            + 0.2 * beds)


@dataclass
class RankedSpecialist:
    user_id: UUID
    full_name: str
    hospital_id: UUID
    hospital_name: str
    roster_id: UUID
    travel_minutes: float
    active_cases: int
    avg_response_minutes: float | None
    score: float = 0.0
    breakdown: dict = field(default_factory=dict)
    last_alerted_at: datetime | None = None

    def as_dict(self) -> dict:
        return {
            "user_id": str(self.user_id),
            "full_name": self.full_name,
            "hospital_id": str(self.hospital_id),
            "hospital_name": self.hospital_name,
            "travel_minutes": round(self.travel_minutes, 1),
            "active_cases": self.active_cases,
            "avg_response_minutes": (round(self.avg_response_minutes, 1)
                                     if self.avg_response_minutes is not None
                                     else None),
            "score": round(self.score, 3),
            "breakdown": {k: round(v, 3) for k, v in self.breakdown.items()},
        }


def _active_cases(db: Session, user_id: UUID) -> int:
    return db.scalar(
        select(func.count()).select_from(Consultation).where(
            Consultation.assigned_to == user_id,
            Consultation.status == "pending",
        )
    ) or 0


def _avg_response_minutes(db: Session, user_id: UUID) -> float | None:
    seconds = db.scalar(
        select(func.avg(func.extract(
            "epoch", Consultation.responded_at - Consultation.created_at
        ))).where(
            Consultation.assigned_to == user_id,
            Consultation.responded_at.is_not(None),
        )
    )
    return float(seconds) / 60 if seconds is not None else None


def rank_specialists(
    db: Session,
    origin_hospital: Hospital,
    exclude_user_ids: set[UUID] | None = None,
    now: datetime | None = None,
) -> list[RankedSpecialist]:
    now = now or datetime.now(timezone.utc)
    exclude_user_ids = exclude_user_ids or set()

    rows = db.execute(
        select(OnCallRoster, User, Hospital)
        .join(User, User.id == OnCallRoster.user_id)
        .join(Hospital, Hospital.id == OnCallRoster.hospital_id)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            Role.name == "neurosurgeon",
            User.is_active.is_(True),
            Hospital.is_active.is_(True),
            OnCallRoster.is_available.is_(True),
            OnCallRoster.starts_at <= now,
            OnCallRoster.ends_at > now,
        )
    ).all()

    candidates: list[RankedSpecialist] = []
    seen: set[UUID] = set()
    for roster, user, hospital in rows:
        if user.id in exclude_user_ids or user.id in seen:
            continue
        travel = estimate_travel_minutes(origin_hospital, hospital)
        if travel > settings.MAX_TRAVEL_MINUTES:
            continue
        active = _active_cases(db, user.id)
        if active >= roster.max_active_cases:
            continue
        seen.add(user.id)
        candidates.append(RankedSpecialist(
            user_id=user.id, full_name=user.full_name,
            hospital_id=hospital.id, hospital_name=hospital.name,
            roster_id=roster.id, travel_minutes=travel, active_cases=active,
            avg_response_minutes=_avg_response_minutes(db, user.id),
            last_alerted_at=roster.last_alerted_at,
        ))
        candidates[-1].breakdown["capacity"] = capacity_score(hospital)

    for c in candidates:
        travel_s = max(0.0, 1 - c.travel_minutes / settings.MAX_TRAVEL_MINUTES)
        workload_s = 1 / (1 + c.active_cases)
        response_s = (0.5 if c.avg_response_minutes is None
                      else max(0.0, 1 - c.avg_response_minutes / 30))
        c.breakdown.update(travel=travel_s, workload=workload_s,
                           response=response_s)
        c.score = sum(WEIGHTS[k] * c.breakdown[k] for k in WEIGHTS)

    epoch = datetime.min.replace(tzinfo=timezone.utc)
    candidates.sort(key=lambda c: (-round(c.score, 6),
                                   c.last_alerted_at or epoch))
    return candidates
