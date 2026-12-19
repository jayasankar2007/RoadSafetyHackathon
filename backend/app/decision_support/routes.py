from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.core.permissions import require_roles
from app.decision_support.schemas import (
    DecisionEvaluationCreate,
    DecisionEvaluationResponse,
    HeadInjuryAssessmentIn,
    HeadInjuryAssessmentOut,
)
from app.decision_support.service import (
    evaluate_case,
    list_case_evaluations,
    run_head_injury_rules,
)
from app.clinical.service import ClinicalNotFound, ClinicalForbidden


router = APIRouter(
    prefix="/decision-support",
    tags=["Clinical Decision Support"],
)


def handle_error(exc):
    if isinstance(exc, ClinicalNotFound):
        raise HTTPException(status_code=404, detail=str(exc))

    if isinstance(exc, ClinicalForbidden):
        raise HTTPException(status_code=403, detail=str(exc))

    raise exc


@router.post(
    "/cases/{case_id}/evaluate",
    response_model=DecisionEvaluationResponse,
    status_code=status.HTTP_201_CREATED,
)
def evaluate_clinical_case(
    case_id: UUID,
    payload: DecisionEvaluationCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return evaluate_case(
            db=db,
            case_id=case_id,
            user=current_user,
            specialist_review_requested=payload.specialist_review_requested,
            emergency_escalation_activated=payload.emergency_escalation_activated,
            clinician_note=payload.clinician_note,
            head_injury=(
                payload.head_injury.model_dump()
                if payload.head_injury is not None else None
            ),
        )
    except (ClinicalNotFound, ClinicalForbidden) as exc:
        handle_error(exc)


@router.get(
    "/cases/{case_id}/evaluations",
    response_model=list[DecisionEvaluationResponse],
)
def get_clinical_case_evaluations(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return list_case_evaluations(db, case_id, current_user)
    except (ClinicalNotFound, ClinicalForbidden) as exc:
        handle_error(exc)


@router.post(
    "/assess",
    response_model=HeadInjuryAssessmentOut,
)
def preview_head_injury_assessment(
    payload: HeadInjuryAssessmentIn,
    current_user=Depends(require_roles("duty_doctor", "neurosurgeon")),
):
    """Run the head-injury rules without saving anything (live preview)."""
    return run_head_injury_rules(payload.model_dump())
