# Refer-or-Retain

**A specialist decision before the patient moves.**

IIT Madras CoERS Road Safety Hackathon 2027 · **Theme 3: Emergency Care that Saves Crash Victims**
Road users protected: crash victims with head injuries, mostly two-wheeler riders and pedestrians, first seen at district and taluk hospitals without a neurosurgeon.

> Hackathon prototype. All patients, staff and hospitals in this repository are **synthetic**. The clinical rules are **demonstration rules based on published criteria, not clinically validated**. Refer-or-Retain is decision support only: the treating doctor decides, and it must never delay emergency treatment.

| Duty doctor: live rule preview | Neurosurgeon: three-button decision (phone) | Safety net reopens a worsening case |
|---|---|---|
| ![New case](docs/screenshots/02_new_case_preview.png) | ![Specialist card](docs/screenshots/05_specialist_card_mobile.png) | ![Safety net](docs/screenshots/12_safety_net_escalated.png) |

| Case timeline | Generated referral letter |
|---|---|
| ![Timeline](docs/screenshots/08_case_timeline.png) | ![Referral letter](docs/screenshots/13_referral_letter.png) |

---

## Idea summary: the eight required points

### 1. Theme
Theme 3: Emergency Care that Saves Crash Victims. Refer-or-Retain covers the first decision after a head-injured crash victim reaches a hospital: treat here, or transfer, and where to.

### 2. Problem definition
Head-injured crash victims lose hours being passed between hospitals, not on the road. The lone duty doctor at a small hospital cannot tell who truly needs a neurosurgeon and has no fast, accountable way to ask one, so they refer "to be safe". Hubs then fill with patients who did not need them and turn away the ones who do.

### 3. Road users and place
- **Who:** two-wheeler riders and pedestrians with head injuries.
- **Where:** taluk and district hospitals in Tamil Nadu with no neurosurgeon and often no CT; the prototype models Kancheepuram district, with hubs at Chengalpattu and Chennai.
- **When:** mostly at night, when one duty doctor covers the emergency room.

### 4. Proposed solution
A web app on the phones hospitals already have. The duty doctor enters GCS, pupils, vitals and CT in about 30 seconds; rules (GCS bands, Canadian CT Head Rule) suggest a pathway with reasons; the best on-call neurosurgeon is alerted and decides in one tap: Retain, Transfer or Send resource. No reply in 10 minutes escalates to the next surgeon, then the nearest hub. Retained patients are re-checked every 30 minutes, and a one-page referral letter records who decided what, and when.

### 5. Novelty
Existing transfer tools (Pulsara, AIIMS Bilaspur's Aapat Setu, Rajasthan's planned system) start after someone has decided to transfer. Refer-or-Retain starts before that decision, picks the surgeon automatically with escalation, keeps watching retained patients, and records the decision to protect the doctor. We found no system that combines all four.

### 6. Road safety impact
- **Target:** patients who need neurosurgery reach it faster, in one move; fewer needless transfers.
- **Measured by:** minutes from first hospital to definitive care, hospital moves per patient, needless transfers per 1,000, and how fast worsening retained patients are caught.
- **Simulated so far** (1,000 synthetic patients × 30 runs; not field data): median 107 → 67 minutes, slowest 10% 217 → 158, needless transfers 443 → 111 per 1,000, bounced patients 159 → 23 per 1,000.

### 7. Evidence
- Median 437-minute delay to specialist care, 95% caught in referral loops (Karnataka head-injury registry, reported in Deccan Herald, July 2026).
- Over 70% of referrals to PGIMS Rohtak treatable at the referring hospital (The Tribune, September 2025).
- About 1,400 certified neurosurgeons in India (Thieme, Indian Journal of Neurotrauma).
- Tamil Nadu's TAEI trauma registry evaluation found no standard referral criteria (IIT Madras / TNHSRP, 2025).

### 8. Feasibility
- **Who deploys it:** Tamil Nadu's Commissionerate of Trauma Care through TAEI, one district at a time, alongside the trauma registry and 108 ambulances.
- **Rough cost (one district):** open-source software, free; small cloud server about ₹2,000–4,000 a month; Telegram alerts free; no new hardware. Estimates, to be confirmed.
- **Before a pilot:** clinicians approve the rules, a remote-advice protocol, and an on-call neurosurgeon roster.

The sections below cover setup, components, test results and the team.

## 1. Theme and problem

**Theme 3: Emergency Care that Saves Crash Victims.**

**Problem in brief:** head-injured crash victims at district and taluk hospitals without a neurosurgeon lose hours being passed from hospital to hospital, because the lone duty doctor cannot tell who truly needs neurosurgery and has no fast, accountable way to get a specialist's decision. Unnecessary transfers fill the hubs, which then refuse patients who do need them.

**Who gets hurt, where and when:** two-wheeler riders and pedestrians with head injuries, brought at night or off-hours to peripheral government hospitals in Tamil Nadu districts such as Kancheepuram, where CT and neurosurgery are not available on site.

**Evidence:**

- A Karnataka registry of head-injury patients reported a **median of 437 minutes** to specialist care, with **95%** of patients caught in referral loops ("clinical bouncing"). *(NIMHANS registry, as reported in Deccan Herald, July 2026.)*
- PGIMS Rohtak reported that **over 70%** of the 300+ patients referred to it each month could have been treated at the referring hospital (all conditions, not only head injury). *(The Tribune, September 2025.)*
- Tamil Nadu's own trauma registry evaluation found **no standard referral criteria** and poor coordination between peripheral and tertiary hospitals. *(Evaluation of Trauma Registry in Government Health Facilities in Tamil Nadu, IIT Madras / TNHSRP, 2025.)*

**The person under pressure:** a lone duty doctor at a small hospital at night, facing a head injury they cannot treat. They cannot tell whether the patient truly needs a neurosurgeon, so they refer "to be safe". Hubs fill with patients who did not need them and start refusing those who do. The doctor is blamed for referring and blamed for not referring.

## 2. Solution overview

Refer-or-Retain gets the duty doctor a neurosurgeon's decision within minutes, **before** anyone moves:

1. **Rule engine** (GCS bands + Canadian CT Head Rule) suggests one of four pathways with plain-language reasons: *Transfer now*, *Specialist review*, *CT required*, *Retain and observe*.
2. **Automatic specialist selection.** On-call neurosurgeons are ranked by travel time (40%), their hospital's capacity (30%), current workload (20%) and response history (10%). Critical cases go to the **top three at once; the first reply wins**.
3. **One-tap decision** on a phone: **Retain** (with instructions), **Transfer** (to a named hospital, which is alerted immediately), or **Send resource** (blood, remote guidance, specialist visit). The surgeon can **revise** the decision, with a reason, until the ambulance leaves: the original stays in the record, a cancelled transfer tells that hospital to stand down, and a new destination gets a new request.
4. **Escalation.** No reply within 10 minutes alerts the next surgeon. After two rounds with no reply, the case automatically goes to the nearest neurosurgical hub, so silence never strands a patient.
5. **Safety net for retained patients.** Most referral tools stop once a decision is made. Refer-or-Retain keeps watching the patients it decided to keep: re-checks are due every 30 minutes, the previous GCS is fed back to the rules automatically, and if GCS falls by 2 or a pupil changes the case **reopens by itself** and the top three surgeons are alerted. Missed re-checks remind the doctor, then the district coordinator.
6. **One-page referral letter (PDF)** generated from the record: findings, criteria met, rule version, who decided what and when, with signature lines. It replaces the handwritten referral slip and is the doctor's proof that the referral followed a protocol.

**Who uses it**

| User | What they do in Refer-or-Retain |
|---|---|
| Duty doctor at a district or taluk hospital | Enters GCS, pupils, vitals and CT in about 30 seconds; sees the suggested pathway; asks for a specialist; dispatches; gets the referral letter |
| On-call neurosurgeon (on a phone) | Sees a one-screen case card; taps Retain, Transfer or Send resource; can revise until dispatch |
| Receiving hospital emergency desk | Accepts or declines incoming patients; confirms arrival and handover; keeps CT, theatre and ICU capacity up to date |
| District coordinator | Watches the roster and capacity; is alerted when re-checks are missed |

## 3. How it works

```
Duty doctor ──► Rule engine ──► pathway + reasons
     │
     └─► Request specialist ──► ranking ──► alert top 1 (or top 3 if critical)
                                               │
                     no reply in 10 min ◄──────┤
                     └─► next surgeon ... ──► after 2 rounds: nearest hub
                                               │
                   Retain / Transfer / Send resource
                                               │
                     Transfer ─► referral ─► receiving hospital accepts
                                               └─► dispatch ─► arrival ─► handover
```

- **Backend:** Python, FastAPI, PostgreSQL, SQLAlchemy, Alembic, JWT + Argon2 (`backend/`)
- **Frontend:** React, Vite, React Router, Axios; mobile-first; Tamil/English toggle (`frontend/`)
- Key code: `backend/app/decision_support/engine.py` (rules), `backend/app/consultations/ranking.py` (ranking), `backend/app/consultations/workflow.py` (decision, escalation, fallback)

## 4. Setup and run

### Option A: manual (tested end to end)

Needs Python 3.11+, Node 20+ and PostgreSQL 14+.

Unzip the submission (or `git clone https://github.com/jayasankar2007/RoadSafetyHackathon.git`) and open a terminal in the project folder.

```bash

# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
# edit .env: set DB_PASSWORD and SECRET_KEY
createdb -U postgres refer_or_retain
alembic upgrade head
python -m app.demo.seed_demo      # synthetic demo data
uvicorn app.main:app --reload     # http://127.0.0.1:8000/docs

# Frontend (new terminal)
cd frontend
npm install
npm run dev                       # http://localhost:5173
```

Sign in with any demo account; the password is **Demo@1234**. The login page has one-tap buttons for each role.

| Role | Email |
|---|---|
| Duty doctor (Sriperumbudur, no CT) | doctor@demo.ror |
| Neurosurgeon (Chengalpattu) | neuro1@demo.ror |
| Neurosurgeon (Chennai) | neuro2@demo.ror, neuro3@demo.ror |
| Receiving hospital | hub1@demo.ror (Chengalpattu), hub2@demo.ror (Chennai) |
| District coordinator | coordinator@demo.ror |

### Option B: Docker

```bash
docker compose up --build         # then open http://localhost:5173
```

*The Docker setup has not yet been tested end to end; use Option A if it fails.*

### Real phone alerts (optional)

Create a bot with Telegram's @BotFather, put the token in `TELEGRAM_BOT_TOKEN` in `backend/.env`, get your chat id, set `DEMO_TELEGRAM_CHAT_ID`, and re-run `python -m app.demo.seed_demo`. Neurosurgeon alerts then arrive on that phone. Alerts carry a case token and link, never patient-identifying details.

## 5. Data and components

**Datasets (all synthetic; no real patient data is used anywhere)**

| Data | Where | What it is |
|---|---|---|
| Demo district | `backend/app/demo/seed_demo.py` | 4 "Demo" hospitals at approximate town coordinates (Sriperumbudur, Kancheepuram, Chengalpattu, Chennai), 9 staff accounts, an on-call roster |
| Test scenarios | `backend/tests/` | 33 synthetic head-injury cases for the rules; synthetic districts for workflow tests |
| Simulation inputs | `simulation/simulate.py` | Stated assumptions for case mix, referral behaviour and response times, varied in a sensitivity analysis |
| Clinical rules | `backend/app/decision_support/engine.py` | GCS severity bands and the Canadian CT Head Rule (Stiell et al., *The Lancet*, 2001) |

**What is real and what is simulated**

| Real (working code in this repo) | Simulated (cannot be real before submission) |
|---|---|
| Web app for 4 roles, login, role-based access | Patients: synthetic only (no ethics approval for real data) |
| Rule engine with 33 behaviour tests | TAEI registry format: not public; not integrated yet |
| Ranking, broadcast, 10-minute escalation, hub fallback | Hospitals: 4 "Demo" hospitals at approximate town coordinates |
| Referral lifecycle: request, accept, dispatch, arrival, handover | Live hospital capacity: entered by hand on the capacity screen |
| Revising a decision, with reason, until dispatch | |
| Audit timeline for every case | Travel times: straight-line estimate, not live traffic |
| Safety net: scheduled re-checks, auto-reopen, reminders | |
| One-page referral letter (PDF) | |
| Real phone alerts through a Telegram bot (optional) | Clinical validation: not done; needs doctors and real cases |

**Components and cost**

| Component | Used for | Cost |
|---|---|---|
| Python, FastAPI, SQLAlchemy, Alembic, Pydantic | Backend API, rules, workflow | Free, open source |
| PostgreSQL | Database | Free, open source |
| React, Vite, React Router, Axios | Web app for all roles (works on phones) | Free, open source |
| ReportLab | Referral letter PDF | Free, open source |
| Telegram Bot API | Real phone alerts (optional) | Free |
| Small cloud server for a one-district pilot | Hosting | Roughly ₹2,000–4,000 per month *(estimate; check provider pricing)* |
| Android phone + SIM as SMS gateway (planned) | SMS alerts where data is weak | A few hundred rupees per month *(estimate)* |

No new hardware is needed: doctors and surgeons use the phones and computers they already have.

## 6. Results

**Test conditions:** Linux, Python 3.13, PostgreSQL 16, Node 22, headless Chromium; all data synthetic. The full suite was rerun from a fresh clone of this repository. Not yet tested: Windows commands, the Docker setup, a real Telegram message.

**What is demonstrated:**

- **75 automated backend tests pass**: 33 rule-engine scenarios, 18 access-control tests, and 24 end-to-end workflow tests on a real PostgreSQL database (ranking, broadcast, first-reply-wins, transfer creating a referral, escalation, hub fallback, safety-net start, auto-reopen on deterioration, missed re-check reminders, revising a decision and cancelling or redirecting a transfer, case status following the transfer to handover).
- **`backend/scripts/demo_walkthrough.py`** drives one complete case through every role over the live API and downloads its referral letter.
- **`frontend/e2e/ui_e2e.py`** clicks through the same case in a real browser, as each role, including the surgeon revising the destination and the first hospital being told to stand down, then a second case where a retained patient worsens and the safety net reopens it, with no console errors.

Example synthetic run: a 27-year-old rider, GCS 8 with one unreactive pupil, at a taluk hospital without CT. The rules return *Transfer now*; three neurosurgeons are alerted at once; the first replies "Transfer to Chengalpattu" (estimated 48 min); the hub accepts; the ambulance is dispatched; every step appears in the timeline.

**Impact on real patients has not been measured.** That needs a pilot (see Appendix B). What we have is a **simulation** (`simulation/`) of 1,000 head-injury patients per run, 30 runs, on the same demo hospitals:

![Simulated impact](simulation/charts/impact_simulated.png)

| Measure (SIMULATED, mean and 5th–95th percentile) | Today | Rules + specialist, no safety net | Refer-or-Retain with safety net |
|---|---|---|---|
| Median minutes to definitive care, patients needing surgery | 107 (97–121) | 67 (67–67) | 67 (67–67) |
| 90th-percentile minutes to definitive care | 217 (212–251) | 190 (117–207) | 158 (89–207) |
| Unnecessary transfers per 1,000 patients | 443 (406–473) | 111 (98–126) | 111 (98–126) |
| Patients bounced (extra hospital hop) per 1,000 | 159 (141–176) | 23 (14–30) | 23 (14–30) |
| Neurosurgeon alerts per 1,000 patients | 0 | 882 (839–926) | 882 (839–926) |
| Needed surgery but marked low-risk by the rules, per 1,000 | 0 | 2.7 (0–6.5) | 2.7 (0–6.5) |

How to read it:
- **The gain comes from fewer bounces and fewer unnecessary transfers**, not faster driving. It holds across every assumption we varied: the median time to care for patients needing surgery stays at 67 minutes against 90–178 minutes for today's practice ([sensitivity table](simulation/results/summary.md)).
- **The cost is surgeon workload:** about 0.9 alerts per head-injury patient in this model, which overstates it because every mild case with a risk factor is sent to the surgeon.
- **The safety net is what improves the slowest cases.** Without it, patients the rules or the surgeon wrongly keep are found late and the 90th percentile barely moves (217 → 190 minutes). With 30-minute re-checks that reopen the case automatically, it falls to 158 minutes, and to 152 if deterioration is caught within 25 minutes. Wrongly retained patients are still the main safety risk to test in a pilot.
- Every input is an assumption listed in `simulation/simulate.py`; today's practice is modelled generously (doctors never miss a patient who needs surgery).

### Known failure cases and limits

- **Rules are not clinically validated.** They follow published criteria but need review and approval by clinicians before any real use.
- **No network at the hospital:** the web app needs data. Telegram alerts fail without data; SMS fallback is designed but not built.
- **Hub fallback ignores capacity:** it picks the nearest neurosurgical hub even if that hub has no ICU bed.
- **Declined transfers are not re-routed automatically:** the case reopens and the doctor is alerted, but must ask again for another destination.
- **Travel times are straight-line estimates** (road factor 1.3 at 50 km/h), not live traffic; night, rain and rural roads will be slower.
- **Capacity is only as good as manual updates.** A stale "CT working" flag misleads the ranking.
- **Neurosurgeon behaviour is assumed:** the system assumes on-call surgeons will respond to alerts; this is untested.
- **Legal responsibility for remote advice** needs a state protocol.

## 7. Demo and pitch links

- Demo video (2 minutes): [Google Drive](https://drive.google.com/file/d/1w8EanHQoX74d9mCAVaJUvHUAwrlEPdvR/view?usp=drive_link)
- Pitch deck: [`docs/submission/Refer_or_Retain_Pitch_Deck.pptx`](docs/submission/Refer_or_Retain_Pitch_Deck.pptx)
- Idea submission: [`docs/submission/Refer_or_Retain_Idea_Submission.pdf`](docs/submission/Refer_or_Retain_Idea_Submission.pdf)

## 8. Team

**Team Neuro Nexus**, Saveetha Engineering College, Chennai

| Member | Role |
|---|---|
| Jayasankar Gnanadesigan (ECE) | Product, Research & Development |
| Madhumithra P | Full-Stack Developer (front end & back end) |
| Padmasree P | Full-Stack Developer (front end & back end) |

---

## Appendix A. Feasibility and adoption

- **Who deploys it:** the Tamil Nadu Commissionerate of Trauma Care / TAEI, district by district.
- **What it needs:** no new hardware. Doctors and surgeons use their existing phones; one small server per state or region.
- **Rough running cost for a one-district pilot** *(estimates, check current provider pricing)*: a small cloud server, roughly ₹2,000–4,000 per month; Telegram alerts are free; an optional SMS gateway on an Android phone with a SIM plan, a few hundred rupees per month.
- **To run after a pilot:** an on-call neurosurgeon roster per district, a referral protocol approved by clinicians, and staff to keep hospital capacity updated.

## Appendix B. Roadmap

1. Clinician review of the rules; replace demo thresholds with an approved protocol.
2. SMS-first alerts and offline case entry for low-network hospitals.
3. TAEI registry export once the official format is available.
4. Capacity-aware hub fallback and automatic re-routing after a decline.
5. One-district pilot measured with TAEI's own data: hospital hops per patient, minutes to definitive care, unnecessary transfers.

## Appendix C. Credits and data sources

- Canadian CT Head Rule: Stiell IG et al., *The Lancet*, 2001.
- Glasgow Coma Scale severity bands: standard clinical convention.
- Map coordinates for demo hospitals are approximate town locations, not real hospital records.
- Open-source libraries: FastAPI, SQLAlchemy, Alembic, Pydantic, React, Vite, React Router, Axios, Playwright (testing).
