
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.permissions import require_roles
from app.database.session import get_db
from app.clinical import service
from app.clinical.schemas import (
    PatientCreate,
    PatientResponse,
    ClinicalCaseCreate,
    ClinicalCaseResponse,
    ObservationCreate,
    ObservationResponse,
)

router = APIRouter(prefix="/clinical", tags=["Clinical Cases"])


def handle_clinical_error(exc):
    if isinstance(exc, service.ClinicalNotFound):
        raise HTTPException(status_code=404, detail=str(exc))

    if isinstance(exc, service.ClinicalForbidden):
        raise HTTPException(status_code=403, detail=str(exc))

    if isinstance(exc, service.ClinicalConflict):
        raise HTTPException(status_code=409, detail=str(exc))


@router.post(
    "/patients",
    response_model=PatientResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_patient(
    payload: PatientCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return service.create_patient(
            db,
            current_user.id,
            payload.model_dump(),
        )
    except (
        service.ClinicalNotFound,
        service.ClinicalForbidden,
        service.ClinicalConflict,
    ) as exc:
        handle_clinical_error(exc)


@router.get("/patients", response_model=list[PatientResponse])
def get_patients(
    hospital_id: UUID = Query(...),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return service.list_patients(
            db, current_user.id, hospital_id
        )
    except (
        service.ClinicalNotFound,
        service.ClinicalForbidden,
    ) as exc:
        handle_clinical_error(exc)


@router.post(
    "/cases",
    response_model=ClinicalCaseResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_case(
    payload: ClinicalCaseCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return service.create_case(
            db,
            current_user.id,
            payload.model_dump(),
        )
    except (
        service.ClinicalNotFound,
        service.ClinicalForbidden,
    ) as exc:
        handle_clinical_error(exc)


@router.get("/cases", response_model=list[ClinicalCaseResponse])
def get_cases(
    hospital_id: UUID = Query(...),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return service.list_cases(
            db, current_user.id, hospital_id
        )
    except (
        service.ClinicalNotFound,
        service.ClinicalForbidden,
    ) as exc:
        handle_clinical_error(exc)


@router.get("/cases/{case_id}", response_model=ClinicalCaseResponse)
def get_case_details(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return service.get_case(
            db, current_user.id, case_id
        )
    except (
        service.ClinicalNotFound,
        service.ClinicalForbidden,
    ) as exc:
        handle_clinical_error(exc)


@router.post(
    "/cases/{case_id}/observations",
    response_model=ObservationResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_observation(
    case_id: UUID,
    payload: ObservationCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return service.add_observation(
            db,
            current_user.id,
            case_id,
            payload.model_dump(),
        )
    except (
        service.ClinicalNotFound,
        service.ClinicalForbidden,
    ) as exc:
        handle_clinical_error(exc)


@router.get(
    "/cases/{case_id}/observations",
    response_model=list[ObservationResponse],
)
def get_observations(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return service.list_observations(
            db, current_user.id, case_id
        )
    except (
        service.ClinicalNotFound,
        service.ClinicalForbidden,
    ) as exc:
        handle_clinical_error(exc)
