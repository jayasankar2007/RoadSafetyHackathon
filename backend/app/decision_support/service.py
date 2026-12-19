from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clinical.service import get_case
from app.decision_support.models import DecisionRule, DecisionEvaluation
from app.decision_support.engine import (
    RULE_SET_VERSION,
    CTStatus,
    HeadInjuryInput,
    PupilStatus,
    assess,
)


def run_head_injury_rules(head_injury: dict) -> dict:
    """Run the rule engine on a validated head-injury payload."""
    data = dict(head_injury)
    data["pupils"] = PupilStatus(data["pupils"])
    data["ct_status"] = CTStatus(data.get("ct_status", "not_done"))
    return assess(HeadInjuryInput(**data)).as_dict()


def evaluate_case(
    db: Session,
    case_id,
    user,
    specialist_review_requested: bool,
    emergency_escalation_activated: bool,
    clinician_note: str | None,
    head_injury: dict | None = None,
):
    # Verify that the clinician can access this case.
    case = get_case(db, user.id, case_id)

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

    if head_injury is not None:
        from app.consultations.watch import previous_gcs

        if head_injury.get("previous_gcs_total") is None:
            head_injury = {**head_injury,
                           "previous_gcs_total": previous_gcs(db, case_id)}
        result = run_head_injury_rules(head_injury)
        input_data["head_injury"] = head_injury
        matched_rules.extend(
            [r["code"] for r in result["reasons"]]
            + [a["code"] for a in result["alerts"]]
        )
        actions.insert(0, {
            "action_code": f"pathway_{result['pathway'].lower()}",
            "rule_code": result["rule_set_version"],
            "description": result["next_action"],
            "assessment": result,
        })
        versions.append(RULE_SET_VERSION)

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

    if head_injury is not None:
        from app.consultations.watch import on_assessment

        on_assessment(db, case, result, user)

    db.refresh(evaluation)
    return evaluation


def list_case_evaluations(db: Session, case_id, user):
    get_case(db, user.id, case_id)

    return db.scalars(
        select(DecisionEvaluation)
        .where(DecisionEvaluation.case_id == case_id)
        .order_by(DecisionEvaluation.created_at.desc())
    ).all()