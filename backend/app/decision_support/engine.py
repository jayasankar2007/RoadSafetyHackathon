"""Head-injury decision-support rule engine for Refer-or-Retain.

This module is pure Python: no database, no network. Given a structured
head-injury assessment it returns a suggested pathway, an urgency level and
the reasons behind it, so the duty doctor can see exactly why.

Sources the rules are based on:
- Glasgow Coma Scale severity bands (13-15 mild, 9-12 moderate, 3-8 severe).
- Canadian CT Head Rule (Stiell et al., Lancet 2001) for minor head injury:
  high-risk and medium-risk factors that indicate a CT scan.

IMPORTANT: these are DEMONSTRATION rules for a hackathon prototype. They have
not been clinically validated for this use and must be reviewed and approved
by qualified clinicians before any real deployment. The output is decision
support only; it never replaces the treating doctor's judgement and must never
delay emergency treatment.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

RULE_SET_VERSION = "RoR-HI-demo-1"

DISCLAIMER = (
    "Decision support only, based on published criteria (GCS bands, Canadian "
    "CT Head Rule). Demonstration rules, not clinically validated. The treating "
    "doctor decides."
)


class Pathway(str, Enum):
    IMMEDIATE_TRANSFER = "IMMEDIATE_TRANSFER"
    SPECIALIST_REVIEW = "SPECIALIST_REVIEW"
    CT_REQUIRED = "CT_REQUIRED"
    RETAIN_OBSERVE = "RETAIN_OBSERVE"


class Urgency(str, Enum):
    CRITICAL = "critical"
    URGENT = "urgent"
    ROUTINE = "routine"


class PupilStatus(str, Enum):
    BOTH_REACTIVE = "both_reactive"
    ONE_UNREACTIVE = "one_unreactive"
    BOTH_UNREACTIVE = "both_unreactive"


class CTStatus(str, Enum):
    NOT_DONE = "not_done"          # CT available but not yet performed
    DONE = "done"                  # CT performed; findings recorded
    UNAVAILABLE = "unavailable"    # no working CT at this hospital


_URGENCY_ORDER = {Urgency.ROUTINE: 0, Urgency.URGENT: 1, Urgency.CRITICAL: 2}


@dataclass
class HeadInjuryInput:
    age_years: int
    gcs_eye: int          # 1-4
    gcs_verbal: int       # 1-5
    gcs_motor: int        # 1-6
    pupils: PupilStatus

    systolic_bp: int | None = None
    heart_rate: int | None = None
    spo2: int | None = None
    hours_since_injury: float | None = None
    previous_gcs_total: int | None = None

    ct_status: CTStatus = CTStatus.NOT_DONE
    ct_intracranial_bleed: bool | None = None
    ct_midline_shift: bool | None = None
    ct_depressed_fracture: bool | None = None

    # Canadian CT Head Rule features. None means "not recorded".
    suspected_open_or_depressed_fracture: bool | None = None
    basal_skull_fracture_signs: bool | None = None
    vomiting_episodes: int | None = None
    amnesia_before_impact_30min: bool | None = None
    dangerous_mechanism: bool | None = None
    loss_of_consciousness: bool | None = None
    on_anticoagulants: bool | None = None
    post_injury_seizure: bool | None = None


@dataclass
class Reason:
    code: str
    text: str

    def as_dict(self) -> dict:
        return {"code": self.code, "text": self.text}


@dataclass
class AssessmentResult:
    pathway: Pathway
    urgency: Urgency
    gcs_total: int
    severity: str
    reasons: list[Reason]
    alerts: list[Reason] = field(default_factory=list)
    not_recorded: list[str] = field(default_factory=list)
    next_action: str = ""
    notify_specialist: bool = False
    wait_for_specialist: bool = True
    rule_set_version: str = RULE_SET_VERSION
    disclaimer: str = DISCLAIMER

    def as_dict(self) -> dict:
        return {
            "pathway": self.pathway.value,
            "urgency": self.urgency.value,
            "gcs_total": self.gcs_total,
            "severity": self.severity,
            "reasons": [r.as_dict() for r in self.reasons],
            "alerts": [a.as_dict() for a in self.alerts],
            "not_recorded": self.not_recorded,
            "next_action": self.next_action,
            "notify_specialist": self.notify_specialist,
            "wait_for_specialist": self.wait_for_specialist,
            "rule_set_version": self.rule_set_version,
            "disclaimer": self.disclaimer,
        }

    @property
    def rule_codes(self) -> list[str]:
        return [r.code for r in self.reasons] + [a.code for a in self.alerts]


class InvalidAssessment(ValueError):
    pass


def _validate(data: HeadInjuryInput) -> None:
    checks = [
        (1 <= data.gcs_eye <= 4, "GCS eye response must be 1-4"),
        (1 <= data.gcs_verbal <= 5, "GCS verbal response must be 1-5"),
        (1 <= data.gcs_motor <= 6, "GCS motor response must be 1-6"),
        (0 <= data.age_years <= 120, "Age must be 0-120 years"),
    ]
    for ok, message in checks:
        if not ok:
            raise InvalidAssessment(message)


def _bump(current: Urgency, new: Urgency) -> Urgency:
    return new if _URGENCY_ORDER[new] > _URGENCY_ORDER[current] else current


OBSERVATION_PLAN = (
    "Retain and observe: record GCS and pupils every 30 minutes until GCS 15, "
    "then continue regular checks. Re-run this assessment immediately if GCS "
    "falls by 1 or more, a pupil changes, or vomiting or severe headache "
    "develops."
)


def assess(data: HeadInjuryInput) -> AssessmentResult:
    """Return the suggested pathway for one head-injury assessment."""
    _validate(data)

    gcs = data.gcs_eye + data.gcs_verbal + data.gcs_motor
    if gcs <= 8:
        severity = "severe"
    elif gcs <= 12:
        severity = "moderate"
    else:
        severity = "mild"

    reasons: list[Reason] = []
    alerts: list[Reason] = []
    not_recorded: list[str] = []
    urgency = Urgency.ROUTINE

    # --- Physiology alerts: never change the head-injury pathway on their own,
    # but they raise urgency and tell the doctor to look for other causes.
    if data.systolic_bp is not None and data.systolic_bp < 90:
        alerts.append(Reason(
            "HYPOTENSION",
            f"Systolic BP {data.systolic_bp} mmHg: treat shock first and look "
            "for bleeding elsewhere; low BP also worsens brain injury.",
        ))
        urgency = _bump(urgency, Urgency.URGENT)
    if data.spo2 is not None and data.spo2 < 94:
        alerts.append(Reason(
            "HYPOXIA",
            f"SpO2 {data.spo2}%: give oxygen and secure the airway; low oxygen "
            "worsens brain injury.",
        ))
        urgency = _bump(urgency, Urgency.URGENT)

    # --- Critical triggers: transfer now, alert the specialist, do not wait.
    critical: list[Reason] = []
    if gcs <= 8:
        critical.append(Reason(
            "SEVERE_TBI",
            f"GCS {gcs} (severe head injury): protect the airway and transfer "
            "to a neurosurgical centre.",
        ))
    if data.pupils == PupilStatus.ONE_UNREACTIVE:
        critical.append(Reason(
            "PUPIL_UNILATERAL_UNREACTIVE",
            "One pupil unreactive: possible brain compression.",
        ))
    elif data.pupils == PupilStatus.BOTH_UNREACTIVE:
        critical.append(Reason(
            "PUPILS_BILATERAL_UNREACTIVE",
            "Both pupils unreactive: critical brain injury.",
        ))
    if data.previous_gcs_total is not None and data.previous_gcs_total - gcs >= 2:
        critical.append(Reason(
            "GCS_DETERIORATION",
            f"GCS fell from {data.previous_gcs_total} to {gcs}: the patient is "
            "deteriorating.",
        ))
    if data.ct_status == CTStatus.DONE and data.ct_midline_shift:
        critical.append(Reason(
            "CT_MIDLINE_SHIFT",
            "CT shows midline shift: likely needs urgent neurosurgery.",
        ))

    if critical:
        return AssessmentResult(
            pathway=Pathway.IMMEDIATE_TRANSFER,
            urgency=Urgency.CRITICAL,
            gcs_total=gcs,
            severity=severity,
            reasons=critical,
            alerts=alerts,
            not_recorded=not_recorded,
            next_action=(
                "Stabilise airway, breathing and circulation and transfer now to "
                "the neurosurgical hub. The specialist and receiving hospital are "
                "alerted in parallel; do not wait for a reply before moving."
            ),
            notify_specialist=True,
            wait_for_specialist=False,
        )

    # --- Positive CT without shift, or moderate injury: specialist decides.
    if data.ct_status == CTStatus.DONE and (
        data.ct_intracranial_bleed or data.ct_depressed_fracture
    ):
        found = []
        if data.ct_intracranial_bleed:
            found.append("intracranial bleed")
        if data.ct_depressed_fracture:
            found.append("depressed skull fracture")
        reasons.append(Reason(
            "CT_POSITIVE",
            f"CT shows {' and '.join(found)}: neurosurgeon decides retain or "
            "transfer.",
        ))
        return AssessmentResult(
            pathway=Pathway.SPECIALIST_REVIEW,
            urgency=_bump(urgency, Urgency.URGENT),
            gcs_total=gcs, severity=severity, reasons=reasons, alerts=alerts,
            not_recorded=not_recorded,
            next_action="Send key CT slices and this summary to the on-call "
                        "neurosurgeon. Continue observations every 15 minutes.",
            notify_specialist=True,
        )

    if severity == "moderate":
        reasons.append(Reason(
            "MODERATE_TBI",
            f"GCS {gcs} (moderate head injury): needs a CT and neurosurgical "
            "opinion.",
        ))
        return AssessmentResult(
            pathway=Pathway.SPECIALIST_REVIEW,
            urgency=_bump(urgency, Urgency.URGENT),
            gcs_total=gcs, severity=severity, reasons=reasons, alerts=alerts,
            not_recorded=not_recorded,
            next_action="Get a CT if available and send the case to the on-call "
                        "neurosurgeon. Observe every 15 minutes meanwhile.",
            notify_specialist=True,
        )

    # --- Mild head injury (GCS 13-15): Canadian CT Head Rule.
    for name in (
        "suspected_open_or_depressed_fracture", "basal_skull_fracture_signs",
        "vomiting_episodes", "amnesia_before_impact_30min",
        "dangerous_mechanism", "on_anticoagulants", "post_injury_seizure",
    ):
        if getattr(data, name) is None:
            not_recorded.append(name)

    # The Canadian CT Head Rule does not apply to these patients.
    exclusions: list[Reason] = []
    if data.age_years < 16:
        exclusions.append(Reason("CCHR_EXCLUDED_CHILD",
                                 "Under 16: adult CT rule does not apply."))
    if data.on_anticoagulants:
        exclusions.append(Reason("CCHR_EXCLUDED_ANTICOAGULANT",
                                 "On blood thinners: higher bleeding risk."))
    if data.post_injury_seizure:
        exclusions.append(Reason("CCHR_EXCLUDED_SEIZURE",
                                 "Seizure after injury."))

    high: list[Reason] = []
    if gcs < 15:
        if data.hours_since_injury is None or data.hours_since_injury >= 2:
            when = ("2 or more hours after injury"
                    if data.hours_since_injury is not None
                    else "time since injury not recorded")
            high.append(Reason("CCHR_GCS_BELOW_15",
                               f"GCS {gcs}, below 15 ({when})."))
    if data.suspected_open_or_depressed_fracture:
        high.append(Reason("CCHR_OPEN_DEPRESSED_FRACTURE",
                           "Suspected open or depressed skull fracture."))
    if data.basal_skull_fracture_signs:
        high.append(Reason("CCHR_BASAL_SKULL_FRACTURE",
                           "Signs of basal skull fracture."))
    if data.vomiting_episodes is not None and data.vomiting_episodes >= 2:
        high.append(Reason("CCHR_VOMITING",
                           f"Vomited {data.vomiting_episodes} times."))
    if data.age_years >= 65:
        high.append(Reason("CCHR_AGE_65_PLUS", "Age 65 or over."))

    medium: list[Reason] = []
    if data.amnesia_before_impact_30min:
        medium.append(Reason("CCHR_AMNESIA_30MIN",
                             "Amnesia for 30 minutes or more before impact."))
    if data.dangerous_mechanism:
        medium.append(Reason(
            "CCHR_DANGEROUS_MECHANISM",
            "Dangerous mechanism (e.g. pedestrian or rider struck, ejected, "
            "fall from height).",
        ))

    needs_ct = bool(exclusions or high or medium)
    reasons.extend(exclusions + high + medium)

    if not needs_ct:
        reasons.append(Reason(
            "CCHR_LOW_RISK",
            "Mild head injury with no high- or medium-risk factors recorded.",
        ))
        return AssessmentResult(
            pathway=Pathway.RETAIN_OBSERVE, urgency=urgency, gcs_total=gcs,
            severity=severity, reasons=reasons, alerts=alerts,
            not_recorded=not_recorded, next_action=OBSERVATION_PLAN,
        )

    ct_urgency = Urgency.URGENT if (high or exclusions) else Urgency.ROUTINE

    if data.ct_status == CTStatus.DONE:
        # CT done and negative (positive findings returned earlier).
        reasons.append(Reason("CT_NEGATIVE",
                              "CT done: no bleed, shift or depressed fracture."))
        return AssessmentResult(
            pathway=Pathway.RETAIN_OBSERVE, urgency=urgency, gcs_total=gcs,
            severity=severity, reasons=reasons, alerts=alerts,
            not_recorded=not_recorded, next_action=OBSERVATION_PLAN,
        )

    if data.ct_status == CTStatus.UNAVAILABLE:
        reasons.append(Reason("CT_UNAVAILABLE",
                              "CT is indicated but not available here."))
        return AssessmentResult(
            pathway=Pathway.SPECIALIST_REVIEW,
            urgency=_bump(urgency, ct_urgency),
            gcs_total=gcs, severity=severity, reasons=reasons, alerts=alerts,
            not_recorded=not_recorded,
            next_action="Ask the on-call neurosurgeon whether to transfer for CT "
                        "or observe here. Observe every 30 minutes meanwhile.",
            notify_specialist=True,
        )

    return AssessmentResult(
        pathway=Pathway.CT_REQUIRED,
        urgency=_bump(urgency, ct_urgency),
        gcs_total=gcs, severity=severity, reasons=reasons, alerts=alerts,
        not_recorded=not_recorded,
        next_action="Do a non-contrast CT head here, record the findings and "
                    "re-run this assessment.",
    )
