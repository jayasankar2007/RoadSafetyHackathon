# Refer-or-Retain | Backend

### Connecting Hospitals. Coordinating Emergency Care.

**IIT Madras CoERS Road Safety Hackathon 2027**  
**Theme 3: Emergency Care that Saves Crash Victims**

## About the Project

Refer-or-Retain is a hospital referral coordination and clinical decision-support platform designed to support emergency head-injury case management and improve communication between referring hospitals, neurosurgeons, receiving hospitals, and district coordinators.

The backend provides a centralized system for clinical case management, specialist consultations, referral coordination, notifications, and activity tracking.

## Technology Stack

- **Language:** Python
- **Framework:** FastAPI
- **Database:** PostgreSQL
- **ORM:** SQLAlchemy
- **Migrations:** Alembic
- **Validation:** Pydantic
- **Authentication:** JWT and Argon2id
- **API Documentation:** Swagger / OpenAPI
- **Testing:** Pytest

## Implemented Features

### 1. Authentication and Authorization
- JWT-based authentication.
- Secure password hashing.
- Role-based access control.
- Five user roles: Duty Doctor, Neurosurgeon, Receiving Hospital, District Coordinator, and Admin.

### 2. Hospital and District Management
- Hospital and district registration.
- Hospital and district membership management.
- Organizational access control.

### 3. Patient and Clinical Case Management
- Patient record creation.
- Clinical case creation and retrieval.
- Clinical observation recording.
- Case status management.

### 4. Clinical Decision Support
- Head-injury rule engine: GCS severity bands and the Canadian CT Head Rule
  (demonstration rules, not clinically validated).
- Live assessment preview and stored, versioned evaluations.
- Clinician-entered specialist-review requests.
- Emergency-escalation workflow flags.
- Decision evaluation recording and retrieval.

### 5. Specialist Consultation
- Automatic ranking of on-call neurosurgeons (travel, capacity, workload, response).
- Broadcast to the top three for critical cases; first reply wins.
- Three-way decision: Retain, Transfer, Send resource.
- Escalation after 10 minutes and fallback to the nearest neurosurgical hub.
- On-call roster and availability; optional Telegram alerts.

### 6. Referral Management
- Referral creation and tracking.
- Incoming and outgoing referrals.
- Acceptance and decline management.
- Dispatch and arrival tracking.
- Referral completion.

### 7. Notification System
- In-app notifications.
- User-specific notification retrieval.
- Read and unread status management.
- Referral-related notifications.

### 8. Offline Synchronization API
- Batch operation submission.
- Idempotency-key support.
- Duplicate operation detection.
- Conflict handling.
- Synchronization status retrieval.

### 9. Audit Logging
- Referral lifecycle activity tracking.
- User action recording.
- Administrative audit-log retrieval.

## System Architecture

The application follows a modular monolithic architecture built around REST APIs.

```text
             Client Application
                    |
               FastAPI
                    |
          Authentication & RBAC
                    |
             API Modules
                    |
    +---------------+---------------+
    |       |       |       |       |
 Clinical Decision Consult Referrals
    |       |       |       |       |
    +---------------+---------------+
                    |
              SQLAlchemy
                    |
               PostgreSQL
                    |
              Audit Logs
```

**API Base Path:** `/api/v1`

## Project Structure

```text
backend/
├── app/
│   ├── auth/
│   ├── core/
│   ├── database/
│   ├── users/
│   ├── organizations/
│   ├── clinical/
│   ├── decision_support/
│   ├── consultations/
│   ├── referrals/
│   ├── notifications/
│   ├── sync/
│   ├── audit/
│   └── main.py
├── migrations/
├── tests/
├── .env.example
├── alembic.ini
├── requirements.txt
└── README.md
```

## Installation and Execution

**1. Clone the repository**

```bash
git clone https://github.com/jayasankar2007/RoadSafetyHackathon.git
cd RoadSafetyHackathon/backend
```

**2. Create a virtual environment**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

**4. Configure environment variables**

Create a `.env` file using `.env.example` and configure the PostgreSQL connection and application secrets.

**5. Apply database migrations**

```bash
alembic upgrade head
```

**6. Load synthetic demo data (optional)**

```bash
python -m app.demo.seed_demo
```

**7. Start the application**

```bash
uvicorn app.main:app --reload
```

**Swagger API Documentation:** `http://127.0.0.1:8000/docs`

## Testing

Automated testing is implemented using Pytest and FastAPI TestClient.

**61 automated tests pass**:

- 18 health, authentication and role-based access tests across all modules
- 33 head-injury rule-engine scenarios (`tests/test_rule_engine.py`)
- 10 end-to-end specialist-workflow tests on a real PostgreSQL database
  (`tests/test_workflow_integration.py`). These delete all data, so they run
  only when `DB_NAME` contains `test`; otherwise they are skipped.

Major referral lifecycle operations have also been manually verified using Swagger UI with synthetic test data.

Run the test suite:

```bash
python -m pytest -v
```

## Project Vision

Refer-or-Retain aims to create a connected emergency referral ecosystem where hospitals and specialists can coordinate critical information and referral workflows through a centralized platform.

**Better coordination. Faster communication. More connected emergency care.**

*Refer-or-Retain is a clinical coordination prototype. It does not replace clinical judgment or independently diagnose or prescribe treatment.*
