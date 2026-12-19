from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clinical.service import get_case
from app.decision_support.models import DecisionRule, DecisionEvaluation


def evaluate_case(
    db: Session,
    case_id,
    user,
    specialist_review_requested: bool,
    emergency_escalation_activated: bool,
    clinician_note: str | None,
):
    # Verify that the clinician can access this case.
    get_case(db, case_id, user)

    input_data = {
        "specialist_review_requested": specialist_review_requested,
        "emergency_escalation_activated": emergency_escalation_activated,
    }

    rules = db.scalars(
        select(DecisionRule).where(DecisionRule.is_active.is_(True))
    ).all()

    matched_rules = []
    actions = []

    for rule in rules:
        if input_data.get(rule.trigger_field) is True:
            matched_rules.append(rule.rule_code)
            actions.append({
                "action_code": rule.action_code,
                "rule_code": rule.rule_code,
                "description": rule.description,
            })

    versions = sorted({
        f"{rule.rule_code}:v{rule.version}"
        for rule in rules
    })

    evaluation = DecisionEvaluation(
        case_id=case_id,
        evaluated_by=user.id,
        input_data=input_data,
        matched_rule_codes=matched_rules,
        actions=actions,
        rule_set_version=";".join(versions) or "no-active-rules",
        clinician_note=clinician_note,
    )

    db.add(evaluation)
    db.commit()
    db.refresh(evaluation)

    return evaluation


def list_case_evaluations(db: Session, case_id, user):
    get_case(db, case_id, user)

    return db.scalars(
        select(DecisionEvaluation)
        .where(DecisionEvaluation.case_id == case_id)
        .order_by(DecisionEvaluation.created_at.desc())
    ).all()