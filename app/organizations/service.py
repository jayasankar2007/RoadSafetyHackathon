
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.organizations.models import (
    District,
    Hospital,
    HospitalMembership,
    DistrictMembership,
)
from app.users.models import User, Role


class OrganizationConflict(Exception):
    pass


class OrganizationNotFound(Exception):
    pass


class InvalidOrganizationAssignment(Exception):
    pass


def create_district(db: Session, data: dict) -> District:
    district = District(**data)
    db.add(district)

    try:
        db.commit()
        db.refresh(district)
        return district
    except IntegrityError:
        db.rollback()
        raise OrganizationConflict("District name or code already exists.")


def list_districts(db: Session) -> list[District]:
    return list(
        db.scalars(
            select(District)
            .where(District.is_active.is_(True))
            .order_by(District.name)
        ).all()
    )


def create_hospital(db: Session, data: dict) -> Hospital:
    district = db.get(District, data["district_id"])

    if district is None or not district.is_active:
        raise OrganizationNotFound("Active district not found.")

    hospital = Hospital(**data)
    db.add(hospital)

    try:
        db.commit()
        db.refresh(hospital)
        return hospital
    except IntegrityError:
        db.rollback()
        raise OrganizationConflict("Hospital code already exists.")


def list_hospitals(
    db: Session, district_id=None
) -> list[Hospital]:
    query = select(Hospital).where(Hospital.is_active.is_(True))

    if district_id:
        query = query.where(Hospital.district_id == district_id)

    return list(
        db.scalars(query.order_by(Hospital.name)).all()
    )


def assign_hospital_membership(
    db: Session, data: dict
) -> HospitalMembership:
    user = db.get(User, data["user_id"])
    hospital = db.get(Hospital, data["hospital_id"])

    if user is None or not user.is_active:
        raise OrganizationNotFound("Active user not found.")

    if hospital is None or not hospital.is_active:
        raise OrganizationNotFound("Active hospital not found.")

    existing = db.scalar(
        select(HospitalMembership).where(
            HospitalMembership.user_id == data["user_id"],
            HospitalMembership.hospital_id == data["hospital_id"],
        )
    )

    if existing:
        raise OrganizationConflict("Membership already exists.")

    membership = HospitalMembership(**data)
    db.add(membership)

    try:
        db.commit()
        db.refresh(membership)
        return membership
    except IntegrityError:
        db.rollback()
        raise OrganizationConflict("Membership could not be created.")


def assign_district_membership(
    db: Session, data: dict
) -> DistrictMembership:
    user = db.get(User, data["user_id"])
    district = db.get(District, data["district_id"])

    if user is None or not user.is_active:
        raise OrganizationNotFound("Active user not found.")

    if district is None or not district.is_active:
        raise OrganizationNotFound("Active district not found.")

    coordinator_role = db.scalar(
        select(Role).where(Role.name == "district_coordinator")
    )

    if coordinator_role is None:
        raise InvalidOrganizationAssignment(
            "District coordinator role is not configured."
        )


    from app.users.models import UserRole

    assigned_role = db.scalar(
        select(UserRole).where(
            UserRole.user_id == user.id,
            UserRole.role_id == coordinator_role.id,
        )
    )

    if assigned_role is None:
        raise InvalidOrganizationAssignment(
            "User must have the district_coordinator role."
        )

    existing = db.scalar(
        select(DistrictMembership).where(
            DistrictMembership.user_id == user.id,
            DistrictMembership.district_id == district.id,
        )
    )

    if existing:
        raise OrganizationConflict("District membership already exists.")

    membership = DistrictMembership(**data)
    db.add(membership)

    try:
        db.commit()
        db.refresh(membership)
        return membership
    except IntegrityError:
        db.rollback()
        raise OrganizationConflict(
            "District membership could not be created."
        )
