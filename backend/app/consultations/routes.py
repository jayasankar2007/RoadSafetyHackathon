from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.permissions import require_roles
from app.database.session import get_db

from app.consultations.schemas import (
    ConsultationCreate,
    ConsultationResponseSubmit,
    ConsultationResponse,
)

from app.consultations.service import (
    create_consultation,
    list_case_consultations,
    list_assigned_consultations,
    submit_consultation_response,
    ConsultationNotFound,
    ConsultationForbidden,
    ConsultationConflict,
)

from app.clinical.service import ClinicalNotFound, ClinicalForbidden


router = APIRouter(
    prefix="/consultations",
    tags=["Neurosurgeon Consultations"],
)


def handle_error(exc):
    if isinstance(exc, (ConsultationNotFound, ClinicalNotFound)):
        raise HTTPException(status_code=404, detail=str(exc))

    if isinstance(exc, (ConsultationForbidden, ClinicalForbidden)):
        raise HTTPException(status_code=403, detail=str(exc))

    if isinstance(exc, ConsultationConflict):
        raise HTTPException(status_code=409, detail=str(exc))

    raise exc


@router.post(
    "",
    response_model=ConsultationResponse,
    status_code=status.HTTP_201_CREATED,
)
def request_consultation(
    payload: ConsultationCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return create_consultation(
            db=db,
            case_id=payload.case_id,
            neurosurgeon_id=payload.neurosurgeon_id,
            question=payload.question,
            user=current_user,
        )
    except (
        ConsultationNotFound,
        ConsultationForbidden,
        ClinicalNotFound,
        ClinicalForbidden,
    ) as exc:
        handle_error(exc)


@router.get(
    "/my-assignments",
    response_model=list[ConsultationResponse],
)
def get_my_consultations(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("neurosurgeon")),
):
    return list_assigned_consultations(db, current_user)


@router.get(
    "/cases/{case_id}",
    response_model=list[ConsultationResponse],
)
def get_case_consultations(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return list_case_consultations(db, case_id, current_user)
    except (ClinicalNotFound, ClinicalForbidden) as exc:
        handle_error(exc)


@router.post(
    "/{consultation_id}/respond",
    response_model=ConsultationResponse,
)
def respond_to_consultation(
    consultation_id: UUID,
    payload: ConsultationResponseSubmit,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("neurosurgeon")),
):
    try:
        return submit_consultation_response(
            db=db,
            consultation_id=consultation_id,
            response=payload.response,
            user=current_user,
        )
    except (
        ConsultationNotFound,
        ConsultationForbidden,
        ConsultationConflict,
    ) as exc:
        handle_error(exc)