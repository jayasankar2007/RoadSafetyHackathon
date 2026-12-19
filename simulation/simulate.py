"""District referral simulation: today's practice vs Refer-or-Retain.

SIMULATED DATA. This is a model, not a field trial. Every input below is an
assumption stated in plain words, and the key ones are varied in a
sensitivity analysis so the result is shown as a range, not one number.

Setting: the same four demo hospitals as the app (two without neurosurgery,
two neurosurgical hubs, approximate town coordinates in Kancheepuram /
Chengalpattu / Chennai), with the app's travel estimate (straight line x 1.3
at 50 km/h).

Patients: head-injured crash victims arriving at one of the two peripheral
hospitals. Each has a hidden truth: needs neurosurgical care or not.

TODAY (no decision support, no shared acceptance):
  - The duty doctor refers every patient who needs surgery, plus a share of
    those who do not "to be safe" (P_DEFENSIVE).
  - For each referral the doctor phones hubs one at a time. Each call takes
    time (CALL_MINUTES) and a hub accepts with probability HUB_ACCEPT.
  - Sometimes (P_SEND_UNANNOUNCED) the patient is sent without calling; if the
    hub then refuses, the patient waits there (HOLD_ON_REFUSAL_MIN) and is
    sent on: an extra hospital hop ("clinical bouncing").
  - If no hub accepts by phone, the patient is sent to the nearest hub anyway.

REFER-OR-RETAIN:
  - Rules: severe cases (GCS <= 8 or pupil change) transfer at once while the
    top three surgeons are alerted in parallel; mild low-risk cases are kept.
  - Unclear cases go to the on-call neurosurgeon. Each surgeon replies within
    10 minutes with probability 1 - P_NO_REPLY (reply time uniform 2-10 min);
    otherwise the next surgeon is alerted. After 3 surgeons, fall back to the
    nearest hub.
  - The surgeon chooses a destination that has capacity, so the transfer is
    accepted before the patient moves (one hop), with probability
    SYSTEM_ACCEPT; otherwise one extra hop as today.
  - The surgeon's decision is right with SPECIALIST_SENSITIVITY (transfers a
    patient who needs surgery) and SPECIALIST_SPECIFICITY (retains one who
    does not).
  - Rule misses: a mild case marked low-risk who actually needs surgery is
    found only on re-assessment, after MISSED_DETECTION_MIN.

REFER-OR-RETAIN + SAFETY NET:
  - Same as above, but every retained patient is re-checked on a schedule
    (every 30 minutes) and the case reopens automatically when GCS falls, so
    a wrongly retained patient is found after SAFETY_NET_DETECTION_MIN
    (half an interval on average, plus a missed check now and then, plus the
    time to alert and decide) instead of MISSED_DETECTION_MIN.

Run:  python simulate.py            (writes results/ and charts/)
"""

from __future__ import annotations

import json
import math
import random
import statistics
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

HERE = Path(__file__).parent

# ---- Hospitals (same demo records as backend/app/demo/seed_demo.py) ----
PERIPHERAL = {
    "Sriperumbudur (no CT)": (12.967, 79.947),
    "Kancheepuram (CT)": (12.834, 79.703),
}
HUBS = {
    "Chengalpattu MCH": (12.692, 79.977),
    "Chennai trauma hub": (13.080, 80.275),
}


def travel_minutes(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    km = 2 * r * math.asin(math.sqrt(h))
    return km * 1.3 / 50 * 60


@dataclass(frozen=True)
class Assumptions:
    # Case mix (assumption; mild head injury is the large majority)
    share_mild: float = 0.80
    share_moderate: float = 0.10
    share_severe: float = 0.10
    # Share needing neurosurgical care, by severity (assumption)
    need_mild_low_risk: float = 0.005
    need_mild_risk: float = 0.05
    need_moderate: float = 0.35
    need_severe: float = 0.70
    share_mild_with_risk: float = 0.40      # mild cases with a CT-rule risk factor
    # Today's practice
    p_defensive: float = 0.50               # refers a patient who does not need it
    hub_accept: float = 0.50                # a hub says yes on a given call
    call_minutes: float = 25.0              # time per phone attempt
    p_send_unannounced: float = 0.40
    hold_on_refusal_min: float = 60.0
    # Refer-or-Retain
    p_no_reply: float = 0.30                # a surgeon does not reply in 10 min
    system_accept: float = 0.90             # destination chosen with capacity
    specialist_sensitivity: float = 0.95
    specialist_specificity: float = 0.80
    missed_detection_min: float = 120.0     # found by chance, no safety net
    safety_net_detection_min: float = 40.0  # 30-min re-checks + reopen
    # Common
    stabilise_min: float = 15.0             # minimum time at the first hospital
    patients: int = 1000
    runs: int = 30


@dataclass
class Outcome:
    transfers: int = 0
    unnecessary_transfers: int = 0
    hops: list = field(default_factory=list)            # per transferred patient
    minutes_to_care: list = field(default_factory=list)  # patients needing surgery
    bounced: int = 0
    surgeon_alerts: int = 0
    fallbacks: int = 0
    missed_by_rules: int = 0


def make_patient(rng: random.Random, a: Assumptions) -> dict:
    hospital = rng.choice(list(PERIPHERAL))
    u = rng.random()
    if u < a.share_severe:
        severity, need_p = "severe", a.need_severe
    elif u < a.share_severe + a.share_moderate:
        severity, need_p = "moderate", a.need_moderate
    else:
        severity = "mild"
        risk = rng.random() < a.share_mild_with_risk
        severity = "mild_risk" if risk else "mild_low"
        need_p = a.need_mild_risk if risk else a.need_mild_low_risk
    return {"hospital": hospital, "severity": severity,
            "needs": rng.random() < need_p}


def hubs_by_distance(origin: str) -> list[tuple[str, float]]:
    o = PERIPHERAL[origin]
    return sorted(((h, travel_minutes(o, c)) for h, c in HUBS.items()),
                  key=lambda x: x[1])


def hub_to_hub() -> float:
    a, b = list(HUBS.values())
    return travel_minutes(a, b)


def today(p: dict, rng: random.Random, a: Assumptions, out: Outcome) -> None:
    refer = p["needs"] or rng.random() < a.p_defensive
    if not refer:
        return
    out.transfers += 1
    out.unnecessary_transfers += not p["needs"]
    hubs = hubs_by_distance(p["hospital"])
    minutes = a.stabilise_min
    hops = 1

    if rng.random() < a.p_send_unannounced:
        # Sent to the nearest hub without a call; may be refused there.
        minutes += hubs[0][1]
        if rng.random() >= a.hub_accept:
            out.bounced += 1
            hops += 1
            minutes += a.hold_on_refusal_min + hub_to_hub()
    else:
        accepted = None
        for hub, travel in hubs:
            minutes += rng.uniform(0.6, 1.4) * a.call_minutes
            if rng.random() < a.hub_accept:
                accepted = travel
                break
        if accepted is None:
            # Nobody said yes: send to the nearest hub and hope.
            minutes += hubs[0][1]
            if rng.random() >= a.hub_accept:
                out.bounced += 1
                hops += 1
                minutes += a.hold_on_refusal_min + hub_to_hub()
        else:
            minutes += accepted
    out.hops.append(hops)
    if p["needs"]:
        out.minutes_to_care.append(minutes)


def refer_or_retain(p: dict, rng: random.Random, a: Assumptions,
                    out: Outcome) -> None:
    hubs = hubs_by_distance(p["hospital"])
    sev = p["severity"]

    if sev == "mild_low":
        if p["needs"]:   # missed by the rules; found on re-assessment
            out.missed_by_rules += 1
            out.transfers += 1
            out.hops.append(1)
            out.minutes_to_care.append(a.missed_detection_min + a.stabilise_min
                                       + hubs[0][1])
        return

    if sev == "severe":
        # Transfer now; top three alerted in parallel, no waiting.
        out.surgeon_alerts += 3
        out.transfers += 1
        out.unnecessary_transfers += not p["needs"]
        minutes = a.stabilise_min + hubs[0][1]
        hops = 1
        if rng.random() >= a.system_accept:
            out.bounced += 1
            hops += 1
            minutes += a.hold_on_refusal_min + hub_to_hub()
        out.hops.append(hops)
        if p["needs"]:
            out.minutes_to_care.append(minutes)
        return

    # Moderate, or mild with risk factors: ask the on-call neurosurgeon.
    wait = 0.0
    replied = False
    for _ in range(3):
        out.surgeon_alerts += 1
        if rng.random() >= a.p_no_reply:
            wait += rng.uniform(2, 10)
            replied = True
            break
        wait += 10
    if not replied:
        out.fallbacks += 1
        transfer = True
    elif p["needs"]:
        transfer = rng.random() < a.specialist_sensitivity
    else:
        transfer = rng.random() >= a.specialist_specificity

    if not transfer:
        if p["needs"]:   # specialist wrongly retained; found on re-assessment
            out.transfers += 1
            out.hops.append(1)
            out.minutes_to_care.append(max(wait, a.stabilise_min)
                                       + a.missed_detection_min + hubs[0][1])
        return

    out.transfers += 1
    out.unnecessary_transfers += not p["needs"]
    minutes = max(wait, a.stabilise_min) + hubs[0][1]
    hops = 1
    if rng.random() >= a.system_accept:
        out.bounced += 1
        hops += 1
        minutes += a.hold_on_refusal_min + hub_to_hub()
    out.hops.append(hops)
    if p["needs"]:
        out.minutes_to_care.append(minutes)


def percentile(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    k = (len(s) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def summarise(out: Outcome, patients: int) -> dict:
    per1000 = 1000 / patients
    return {
        "transfers_per_1000": out.transfers * per1000,
        "unnecessary_transfers_per_1000": out.unnecessary_transfers * per1000,
        "share_of_transfers_unnecessary": (out.unnecessary_transfers / out.transfers
                                           if out.transfers else 0.0),
        "bounced_per_1000": out.bounced * per1000,
        "mean_hops_per_transfer": statistics.fmean(out.hops) if out.hops else 0.0,
        "median_minutes_to_care": percentile(out.minutes_to_care, 0.5),
        "p90_minutes_to_care": percentile(out.minutes_to_care, 0.9),
        "surgeon_alerts_per_1000": out.surgeon_alerts * per1000,
        "fallbacks_per_1000": out.fallbacks * per1000,
        "missed_by_rules_per_1000": out.missed_by_rules * per1000,
        "patients_needing_surgery": len(out.minutes_to_care),
    }


ARMS = ("today", "rules_only", "refer_or_retain")


def run(a: Assumptions, seed: int = 2027) -> dict:
    """Mean and 5th-95th percentile across runs, for all three arms."""
    with_net = replace(a, missed_detection_min=a.safety_net_detection_min)
    arms = (("today", today, a), ("rules_only", refer_or_retain, a),
            ("refer_or_retain", refer_or_retain, with_net))
    results = {name: [] for name in ARMS}
    for r in range(a.runs):
        rng_patients = random.Random(seed + r)
        patients = [make_patient(rng_patients, a) for _ in range(a.patients)]
        for name, model, assumptions in arms:
            rng = random.Random(seed * 7 + r)   # same randomness for every arm
            out = Outcome()
            for p in patients:
                model(p, rng, assumptions, out)
            results[name].append(summarise(out, a.patients))

    def band(rows: list[dict]) -> dict:
        return {k: {"mean": statistics.fmean(r[k] for r in rows),
                    "p5": percentile([r[k] for r in rows], 0.05),
                    "p95": percentile([r[k] for r in rows], 0.95)}
                for k in rows[0]}

    return {k: band(v) for k, v in results.items()}


SENSITIVITY = {
    "safety_net_detection_min": [25, 40, 70],
    "p_defensive": [0.3, 0.5, 0.7],
    "hub_accept": [0.3, 0.5, 0.7],
    "p_no_reply": [0.1, 0.3, 0.5],
    "specialist_specificity": [0.6, 0.8, 0.9],
}


def main() -> None:
    base = Assumptions()
    (HERE / "results").mkdir(exist_ok=True)
    main_result = run(base)

    sensitivity = []
    for name, values in SENSITIVITY.items():
        for v in values:
            res = run(replace(base, **{name: v}))
            sensitivity.append({
                "parameter": name, "value": v,
                "today_median_min": res["today"]["median_minutes_to_care"]["mean"],
                "ror_median_min": res["refer_or_retain"]["median_minutes_to_care"]["mean"],
                "today_p90_min": res["today"]["p90_minutes_to_care"]["mean"],
                "ror_p90_min": res["refer_or_retain"]["p90_minutes_to_care"]["mean"],
                "today_unnecessary": res["today"]["unnecessary_transfers_per_1000"]["mean"],
                "ror_unnecessary":
                    res["refer_or_retain"]["unnecessary_transfers_per_1000"]["mean"],
                "today_hops": res["today"]["mean_hops_per_transfer"]["mean"],
                "ror_hops": res["refer_or_retain"]["mean_hops_per_transfer"]["mean"],
            })

    payload = {"label": "SIMULATED - model with stated assumptions, not field data",
               "assumptions": asdict(base), "result": main_result,
               "sensitivity": sensitivity}
    (HERE / "results" / "summary.json").write_text(json.dumps(payload, indent=2))
    write_markdown(payload)
    try:
        from charts import draw
        draw(payload, HERE / "charts")
    except ImportError as exc:
        print("Charts skipped (install matplotlib):", exc)
    print((HERE / "results" / "summary.md").read_text())


ROWS = [
    ("median_minutes_to_care", "Median minutes to definitive care (patients needing surgery)", 0),
    ("p90_minutes_to_care", "90th-percentile minutes to definitive care", 0),
    ("transfers_per_1000", "Transfers per 1,000 head-injury patients", 0),
    ("unnecessary_transfers_per_1000", "Unnecessary transfers per 1,000", 0),
    ("share_of_transfers_unnecessary", "Share of transfers that were unnecessary", 2),
    ("bounced_per_1000", "Patients bounced (extra hospital hop) per 1,000", 0),
    ("mean_hops_per_transfer", "Hospital hops per transferred patient", 2),
    ("surgeon_alerts_per_1000", "Neurosurgeon alerts per 1,000", 0),
    ("fallbacks_per_1000", "Automatic hub fallbacks per 1,000", 0),
    ("missed_by_rules_per_1000", "Needed surgery but marked low-risk by rules, per 1,000", 1),
]


def fmt(band: dict, digits: int) -> str:
    return (f"{band['mean']:.{digits}f} ({band['p5']:.{digits}f}–"
            f"{band['p95']:.{digits}f})")


def write_markdown(payload: dict) -> None:
    res = payload["result"]
    a = payload["assumptions"]
    lines = [
        "# Simulation results (SIMULATED)",
        "",
        f"Model of {a['patients']} head-injury patients per run, {a['runs']} runs. "
        "Values are means with the 5th–95th percentile across runs. "
        "These are outputs of a model with stated assumptions, not field data.",
        "",
        "| Measure | Today | Rules + specialist, no safety net | "
        "Refer-or-Retain with safety net |",
        "|---|---|---|---|",
    ]
    for key, label, digits in ROWS:
        lines.append(f"| {label} | {fmt(res['today'][key], digits)} | "
                     f"{fmt(res['rules_only'][key], digits)} | "
                     f"{fmt(res['refer_or_retain'][key], digits)} |")
    lines += ["", "## Sensitivity: how the result moves when assumptions change", "",
              "Refer-or-Retain here means the full system, with the safety net.", "",
              "| Changed assumption | Value | Median min to care: today → RoR | "
              "90th-percentile min: today → RoR | "
              "Unnecessary transfers /1000: today → RoR | Hops: today → RoR |",
              "|---|---|---|---|---|---|"]
    for s in payload["sensitivity"]:
        lines.append(
            f"| {s['parameter']} | {s['value']} | {s['today_median_min']:.0f} → "
            f"{s['ror_median_min']:.0f} | {s['today_p90_min']:.0f} → "
            f"{s['ror_p90_min']:.0f} | {s['today_unnecessary']:.0f} → "
            f"{s['ror_unnecessary']:.0f} | {s['today_hops']:.2f} → {s['ror_hops']:.2f} |")
    lines += ["", "## Assumptions used", "", "| Assumption | Value |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in a.items()]
    (HERE / "results" / "summary.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
