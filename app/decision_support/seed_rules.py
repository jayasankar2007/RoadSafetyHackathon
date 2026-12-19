from sqlalchemy import select

from app.database.connection import SessionLocal
from app.decision_support.models import DecisionRule


DEFAULT_RULES = [
    {
        "rule_code": "CLINICIAN_SPECIALIST_REVIEW",
        "version": 1,
        "name": "Clinician requests specialist review",
        "trigger_field": "specialist_review_requested",
        "action_code": "request_neurosurgeon_consultation",
        "description": (
            "Records the clinician's request for neurosurgeon review."
        ),
    },
    {
        "rule_code": "CLINICIAN_EMERGENCY_ESCALATION",
        "version": 1,
        "name": "Clinician activates emergency escalation",
        "trigger_field": "emergency_escalation_activated",
        "action_code": "record_emergency_escalation",
        "description": (
            "Records an emergency escalation activated by the clinician."
        ),
    },
]


def seed_rules():
    with SessionLocal() as db:
        for rule_data in DEFAULT_RULES:
            existing = db.scalar(
                select(DecisionRule).where(
                    DecisionRule.rule_code == rule_data["rule_code"]
                )
            )

            if existing is None:
                db.add(DecisionRule(**rule_data))

        db.commit()


if __name__ == "__main__":
    seed_rules()
    print("DECISION SUPPORT WORKFLOW RULES SEEDED SUCCESSFULLY")