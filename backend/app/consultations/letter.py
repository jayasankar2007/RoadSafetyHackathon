"""One-page referral letter generated from the case record.

Replaces the handwritten referral slip with a standard, time-stamped
document: what was found, which criteria were met, who decided what and when.
It is the duty doctor's record that the referral followed a protocol.
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

IST = ZoneInfo("Asia/Kolkata")

EVENT_TEXT = {
    "WATCH_STARTED": "Safety net started (scheduled re-checks)",
    "WATCH_CHECK": "Re-check recorded",
    "WATCH_OVERDUE": "Re-check overdue: reminder sent",
    "WATCH_ESCALATED": "Re-check showed deterioration: case reopened",
    "WATCH_CLOSED": "Safety net closed",
    "SPECIALIST_ALERTED": "Neurosurgeon alerted",
    "SPECIALIST_TIMEOUT": "No reply before deadline",
    "SPECIALIST_DECISION": "Neurosurgeon decision",
    "DECISION_REVISED": "Neurosurgeon revised the decision",
    "REFERRAL_CANCELLED": "Transfer cancelled (hospital told to stand down)",
    "SPECIALIST_FALLBACK": "Automatic fallback to neurosurgical hub",
    "REFERRAL_CREATED": "Transfer request sent",
    "REFERRAL_ACCEPTED": "Receiving hospital accepted",
    "REFERRAL_DECLINED": "Receiving hospital declined",
    "REFERRAL_DISPATCHED": "Ambulance dispatched",
    "REFERRAL_ARRIVED": "Patient arrived",
    "REFERRAL_COMPLETED": "Handover completed",
}

PATHWAY_TEXT = {
    "IMMEDIATE_TRANSFER": "Transfer now",
    "SPECIALIST_REVIEW": "Specialist review",
    "CT_REQUIRED": "CT required",
    "RETAIN_OBSERVE": "Retain and observe",
}


def _t(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(IST).strftime("%d %b %Y, %H:%M IST")


def _yn(value) -> str:
    return "—" if value is None else ("Yes" if value else "No")


def build_letter(data: dict) -> bytes:
    """data: case_token, patient, origin, mechanism, incident_at, assessment,
    decision, referral, timeline, doctor, generated_at."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm,
                            rightMargin=16 * mm, topMargin=14 * mm,
                            bottomMargin=14 * mm,
                            title=f"Referral letter {data['case_token']}")
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["Normal"], fontSize=10, leading=13)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=11,
                           textColor=colors.HexColor("#555555"))
    h1 = ParagraphStyle("h1", parent=body, fontSize=16, leading=20,
                        fontName="Helvetica-Bold")
    h2 = ParagraphStyle("h2", parent=body, fontSize=11.5, leading=15,
                        fontName="Helvetica-Bold", spaceBefore=5, spaceAfter=3)
    grid = TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c8d1cd")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f0f3f1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ])

    def kv(rows, widths=(48 * mm, 130 * mm)):
        t = Table([[Paragraph(f"<b>{k}</b>", body), Paragraph(str(v), body)]
                   for k, v in rows], colWidths=widths)
        t.setStyle(grid)
        return t

    p, a = data["patient"], data.get("assessment") or {}
    hi, res = a.get("input") or {}, a.get("result") or {}
    story = [
        Paragraph("HEAD-INJURY REFERRAL RECORD", h1),
        Paragraph(f"Case <b>{data['case_token']}</b> · from {data['origin']} · "
                  f"generated {_t(data['generated_at'])}", small),
        Paragraph("PROTOTYPE · SYNTHETIC DATA · decision support only; the "
                  "treating doctor is responsible for care.", small),
        Spacer(1, 6),
        Paragraph("Patient and injury", h2),
        kv([("Patient code", p.get("code")),
            ("Age / sex", f"{p.get('age_years') or '—'} / {p.get('sex') or '—'}"),
            ("Mechanism", data.get("mechanism") or "—"),
            ("Time of injury", _t(data.get("incident_at")))]),
    ]

    if hi:
        gcs = hi["gcs_eye"] + hi["gcs_verbal"] + hi["gcs_motor"]
        ct = hi.get("ct_status", "—").replace("_", " ")
        if hi.get("ct_status") == "done":
            ct += (f" (bleed {_yn(hi.get('ct_intracranial_bleed'))}, midline "
                   f"shift {_yn(hi.get('ct_midline_shift'))}, depressed fracture "
                   f"{_yn(hi.get('ct_depressed_fracture'))})")
        story += [
            Paragraph(f"Latest assessment ({_t(a.get('created_at'))})", h2),
            kv([("GCS", f"{gcs} (E{hi['gcs_eye']} V{hi['gcs_verbal']} "
                        f"M{hi['gcs_motor']})"
                        + (f", previous {hi['previous_gcs_total']}"
                           if hi.get("previous_gcs_total") else "")),
                ("Pupils", hi["pupils"].replace("_", " ")),
                ("BP / pulse / SpO2", f"{hi.get('systolic_bp') or '—'} / "
                 f"{hi.get('heart_rate') or '—'} / {hi.get('spo2') or '—'}"),
                ("CT", ct),
                ("Risk factors", f"vomiting {hi.get('vomiting_episodes') if hi.get('vomiting_episodes') is not None else '—'}"
                                 f" · dangerous mechanism {_yn(hi.get('dangerous_mechanism'))}"
                                 f" · blood thinners {_yn(hi.get('on_anticoagulants'))}")]),
        ]
    if res:
        reasons = "<br/>".join(f"• {r['text']}" for r in
                               res["reasons"] + res.get("alerts", []))
        story += [
            Paragraph("Criteria met (rule engine)", h2),
            kv([("Suggested pathway", f"<b>{PATHWAY_TEXT.get(res['pathway'], res['pathway'])}</b>"
                 f" · urgency {res['urgency']}"),
                ("Reasons", reasons),
                ("Rule set", f"{res['rule_set_version']} (GCS bands, Canadian CT "
                             "Head Rule; demonstration rules, not clinically "
                             "validated)")]),
        ]

    d = data.get("decision")
    if d:
        rows = [("Neurosurgeon", d["surgeon"]),
                ("Decision", f"<b>{d['decision']}</b>"),
                ("Decided at", _t(d["responded_at"]))]
        if d.get("destination"):
            rows.append(("Destination", d["destination"]))
        if d.get("resource_type"):
            rows.append(("Resource", d["resource_type"]))
        if d.get("instructions"):
            rows.append(("Instructions", d["instructions"]))
        story += [Paragraph("Specialist decision", h2), kv(rows)]

    r = data.get("referral")
    if r:
        rows = [("Receiving hospital", r["to"]), ("Status", r["status"]),
                ("Hospital response", r.get("response") or "—")]
        if not d:   # e.g. automatic fallback: the reason explains why
            rows.append(("Reason", r["reason"]))
        story += [Paragraph("Transfer", h2), kv(rows)]

    # Merge repeated identical steps (e.g. three surgeons alerted at once).
    events = []
    for e in data.get("timeline") or []:
        if (events and events[-1]["action"] == e["action"]
                and _t(events[-1]["at"]) == _t(e["at"])):
            events[-1]["count"] = events[-1].get("count", 1) + 1
            continue
        events.append(dict(e))
    if events:
        head = ParagraphStyle("hw", parent=body, textColor=colors.white,
                              fontName="Helvetica-Bold")
        rows = [[Paragraph("Time", head), Paragraph("Event", head),
                 Paragraph("By", head)]]
        for e in events:
            rows.append([Paragraph(_t(e["at"]), small),
                         Paragraph(EVENT_TEXT.get(e["action"], e["action"])
                                   + (f" (×{e['count']})" if e.get("count") else ""),
                                   body),
                         Paragraph(e.get("actor") or "—", small)])
        t = Table(rows, colWidths=(44 * mm, 86 * mm, 48 * mm), repeatRows=1)
        t.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c8d1cd")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f3d3a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        story += [Paragraph("Time-stamped record", h2), t]

    sign = Table([[Paragraph(f"<b>Referring doctor</b><br/>{data['doctor']}", body),
                   Paragraph("<b>Signature</b><br/><br/>", body),
                   Paragraph("<b>Date and time</b>", body)]],
                 colWidths=(64 * mm, 64 * mm, 50 * mm))
    sign.setStyle(grid)
    story += [Spacer(1, 8), sign]
    doc.build(story)
    return buf.getvalue()
