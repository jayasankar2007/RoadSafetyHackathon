"""Drive one complete synthetic case through the live API, role by role.

Start the backend and load demo data first:
    python -m app.demo.seed_demo --reset
    uvicorn app.main:app
    python scripts/demo_walkthrough.py [http://127.0.0.1:8000]

Prints each step so you can follow it, and exits non-zero on any failure.
"""

import sys
from datetime import datetime, timezone

import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000") + "/api/v1"
PASSWORD = "Demo@1234"


def login(email: str) -> httpx.Client:
    r = httpx.post(f"{BASE}/auth/login", json={"email": email, "password": PASSWORD})
    r.raise_for_status()
    token = r.json()["access_token"]
    return httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {token}"},
                        timeout=15)


def ok(r: httpx.Response) -> dict | list:
    if r.status_code >= 400:
        print("FAILED", r.request.method, r.request.url, r.status_code, r.text)
        sys.exit(1)
    return r.json()


def step(text: str) -> None:
    print(f"\n== {text}")


step("Duty doctor signs in and opens a case")
doc = login("doctor@demo.ror")
hospital = ok(doc.get("/organizations/my-hospitals"))[0]
print("   at", hospital["name"])
patient = ok(doc.post("/clinical/patients", json={
    "hospital_id": hospital["id"], "patient_code": f"SYN-{datetime.now():%H%M%S}",
    "age_years": 27, "sex": "male"}))
case = ok(doc.post("/clinical/cases", json={
    "patient_id": patient["id"], "originating_hospital_id": hospital["id"],
    "incident_at": datetime.now(timezone.utc).isoformat(),
    "injury_mechanism": "Two-wheeler rider hit by truck, no helmet"}))

step("Rule engine assesses the head injury")
head = {"age_years": 27, "gcs_eye": 2, "gcs_verbal": 2, "gcs_motor": 4,
        "pupils": "one_unreactive", "systolic_bp": 128, "spo2": 96,
        "ct_status": "unavailable", "dangerous_mechanism": True}
evaluation = ok(doc.post(f"/decision-support/cases/{case['id']}/evaluate",
                         json={"head_injury": head,
                               "clinician_note": "Synthetic demo case"}))
result = evaluation["actions"][0]["assessment"]
print(f"   GCS {result['gcs_total']} -> {result['pathway']} ({result['urgency']})")
for reason in result["reasons"]:
    print("   -", reason["text"])

step("Ranking preview: who will be alerted, and why")
for r in ok(doc.get(f"/consultations/ranking/{case['id']}")):
    print(f"   {r['score']:.3f}  {r['full_name']} at {r['hospital_name']}, "
          f"{r['travel_minutes']} min")

step("Doctor requests a specialist decision (critical -> broadcast)")
created = ok(doc.post("/consultations/request", json={
    "case_id": case["id"], "urgency": result["urgency"],
    "question": "GCS 8, left pupil unreactive, no CT here. Transfer?"}))
print(f"   alerted {len(created)} neurosurgeon(s), mode {created[0]['mode']}")

step("Neurosurgeon opens the case card and decides TRANSFER")
neuro = login("neuro2@demo.ror")
mine = [c for c in ok(neuro.get("/consultations/my-assignments"))
        if c["status"] == "pending" and c["case_id"] == case["id"]]
if not mine:
    neuro = login("neuro1@demo.ror")
    mine = [c for c in ok(neuro.get("/consultations/my-assignments"))
            if c["status"] == "pending" and c["case_id"] == case["id"]]
card = ok(neuro.get(f"/consultations/{mine[0]['id']}/details"))
print("   sees:", card["patient"], "| from", card["origin_hospital"]["name"])
dest = next(d for d in card["destinations"] if d["has_neurosurgeon"])
decision = ok(neuro.post(f"/consultations/{mine[0]['id']}/decision", json={
    "decision": "transfer", "destination_hospital_id": dest["id"],
    "instructions": "Intubate if GCS falls further. Head up 30 degrees."}))
print(f"   decision {decision['decision']} -> {dest['name']} "
      f"({dest['travel_minutes']} min)")

step("Receiving hospital sees the incoming patient and accepts")
desk = login("hub1@demo.ror" if "Chengalpattu" in dest["name"] else "hub2@demo.ror")
incoming = [r for r in ok(desk.get("/referrals/incoming"))
            if r["case_id"] == case["id"]][0]
summary = ok(desk.get(f"/referrals/{incoming['id']}/summary"))
print(f"   {summary['case_token']} from {summary['from_hospital']}, "
      f"~{summary['travel_minutes']} min; GCS "
      f"{summary['assessment']['result']['gcs_total']}")
ok(desk.post(f"/referrals/{incoming['id']}/accept",
             json={"response": "Accepted. Theatre on standby."}))

step("Doctor dispatches the ambulance")
ok(doc.post(f"/referrals/{incoming['id']}/dispatch",
            json={"dispatch_notes": "108 ambulance left"}))

step("Case timeline (audit record)")
for e in ok(doc.get(f"/consultations/cases/{case['id']}/timeline")):
    print(f"   {e['at'][11:19]}  {e['action']:<20} {e['actor']}")


step("Doctor downloads the referral letter (PDF)")
letter = doc.get(f"/consultations/cases/{case['id']}/referral-letter")
if letter.status_code != 200 or letter.content[:4] != b"%PDF":
    print("FAILED letter", letter.status_code, letter.text[:200])
    sys.exit(1)
path = f"referral-{case['id'][:8]}.pdf"
with open(path, "wb") as fh:
    fh.write(letter.content)
print(f"   saved {path} ({len(letter.content) // 1024} KB)")

print("\nAll steps completed.")
