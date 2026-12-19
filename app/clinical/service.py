
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clinical.models import (
    Patient,
    ClinicalCase,
    ClinicalObservation,
)
from app.organizations.models import (
    Hospital,
    HospitalMembership,
)


class ClinicalNotFound(Exception):
    pass


class ClinicalForbidden(Exception):
    pass


class ClinicalConflict(Exception):
    pass


def verify_hospital_membership(
    db: Session,
    user_id: UUID,
    hospital_id: UUID,
):
    hospital = db.get(Hospital, hospital_id)

    if hospital is None or not hospital.is_active:
        raise ClinicalNotFound("Active hospital not found.")

    membership = db.scalar(
        select(HospitalMembership).where(
            HospitalMembership.user_id == user_id,
            HospitalMembership.hospital_id == hospital_id,
            HospitalMembership.is_active.is_(True),
        )
    )

    if membership is None:
        raise ClinicalForbidden(
            "You are not assigned to this hospital."
        )


def create_patient(db: Session, user_id: UUID, data: dict):
    verify_hospital_membership(
        db, user_id, data["hospital_id"]
    )

    patient = Patient(
        **data,
        created_by=user_id,
    )

    db.add(patient)

    try:
        db.commit()
        db.refresh(patient)
        return patient
    except IntegrityError:
        db.rollback()
        raise ClinicalConflict(
            "Patient code already exists in this hospital."
        )


def list_patients(
    db: Session,
    user_id: UUID,
    hospital_id: UUID,
):
    verify_hospital_membership(db, user_id, hospital_id)

    return list(
        db.scalars(
            select(Patient)
            .where(Patient.hospital_id == hospital_id)
            .order_by(Patient.created_at.desc())
        ).all()
    )


def create_case(db: Session, user_id: UUID, data: dict):
    hospital_id = data["originating_hospital_id"]

    verify_hospital_membership(db, user_id, hospital_id)

    patient = db.get(Patient, data["patient_id"])

    if patient is None:
        raise ClinicalNotFound("Patient not found.")

    if patient.hospital_id != hospital_id:
        raise ClinicalForbidden(
            "Patient does not belong to the originating hospital."
        )

    case = ClinicalCase(
        **data,
        created_by=user_id,
    )

    db.add(case)
    db.commit()
    db.refresh(case)

    return case


def get_case(
    db: Session,
    user_id: UUID,
    case_id: UUID,
):
    case = db.get(ClinicalCase, case_id)

    if case is None:
        raise ClinicalNotFound("Clinical case not found.")

    verify_hospital_membership(
        db,
        user_id,
        case.originating_hospital_id,
    )

    return case


def list_cases(
    db: Session,
    user_id: UUID,
    hospital_id: UUID,
):
    verify_hospital_membership(db, user_id, hospital_id)

    return list(
        db.scalars(
            select(ClinicalCase)
            .where(
                ClinicalCase.originating_hospital_id == hospital_id
            )
            .order_by(ClinicalCase.created_at.desc())
        ).all()
    )


def add_observation(
    db: Session,
    user_id: UUID,
    case_id: UUID,
    data: dict,
):
    case = get_case(db, user_id, case_id)

    observation = ClinicalObservation(
        case_id=case.id,
        recorded_by=user_id,
        **data,
    )

    db.add(observation)
    db.commit()
    db.refresh(observation)

    return observation


def list_observations(
    db: Session,
    user_id: UUID,
    case_id: UUID,
):
    get_case(db, user_id, case_id)

    return list(
        db.scalars(
            select(ClinicalObservation)
            .where(ClinicalObservation.case_id == case_id)
            .order_by(ClinicalObservation.recorded_at.asc())
        ).all()
    )
