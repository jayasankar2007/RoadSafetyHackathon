# Refer-or-Retain – Backend

## Project Overview
Refer-or-Retain is an emergency-care decision-support system designed to help coordinate specialist consultation and patient transfer decisions for road-accident victims.

The backend manages patient case information, clinical decision-support rules, specialist availability, hospital coordination, notifications, and audit records.

## Technology Stack
- Python
- FastAPI
- PostgreSQL
- SQLAlchemy
- Pydantic
- REST APIs

## Backend Responsibilities

1. **Authentication and Role Management**
   - Login and authentication.
   - Role-based access for doctors, neurosurgeons, receiving hospitals, and administrators.

2. **Patient Case Management**
   - Create and manage emergency cases.
   - Store patient details and clinical observations.
   - Maintain case status and timestamps.

3. **Clinical Decision Support**
   - Implement the applicable Canadian CT Head Rule.
   - Support Glasgow Coma Scale (GCS) recording and classification.
   - Display rule-based assessment results for authorized medical professionals.

4. **CT Scan Management**
   - Handle CT image uploads.
   - Store image references and related case information.

5. **Neurosurgeon Coordination**
   - Retrieve available specialists.
   - Rank specialists using defined criteria.
   - Broadcast consultation requests.
   - Track responses and escalation timers.

6. **Hospital Coordination**
   - Maintain receiving-hospital information.
   - Record manually updated resource availability.
   - Support transfer coordination.

7. **Notifications**
   - Manage Telegram and browser notification integrations.
   - Track notification status and escalation events.

8. **Audit Logging**
   - Record important system actions with timestamps.
   - Maintain traceability of case updates and transfer decisions.

9. **Routing and Data Export**
   - Support hospital-location and route information.
   - Generate case reports and structured exports.

## API Endpoints – Planned

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/login` | User login |
| GET | `/auth/me` | Current user details |
| POST | `/cases` | Create a case |
| GET | `/cases` | Retrieve cases |
| POST | `/cases/{id}/assessment` | Save assessment |
| POST | `/cases/{id}/ct-upload` | Upload CT images |
| GET | `/surgeons` | Retrieve specialists |
| POST | `/cases/{id}/broadcast` | Broadcast consultation request |
| POST | `/requests/{id}/respond` | Submit specialist response |
| POST | `/cases/{id}/transfer` | Record transfer action |
| GET | `/hospitals` | Retrieve hospitals |
| GET | `/routes` | Retrieve route information |
| GET | `/audit-logs` | Retrieve audit records |
| GET | `/cases/{id}/export` | Export case information |

*These are planned endpoints and will be updated as implementation progresses.*

## Project Structure

```text
backend/
│
├── main.py
├── database.py
├── models.py
├── schemas.py
├── auth.py
├── routers/
│   ├── users.py
│   ├── cases.py
│   ├── surgeons.py
│   ├── hospitals.py
│   └── notifications.py
│
├── services/
│   ├── clinical_rules.py
│   ├── ranking.py
│   ├── escalation.py
│   ├── routing.py
│   ├── audit.py
│   └── export.py
│
├── requirements.txt
└── .env.example
```

## Running the Backend

```bash
cd backend

python -m venv .venv

.venv\Scripts\activate

pip install -r requirements.txt

uvicorn main:app --reload
```

Backend API:
`http://127.0.0.1:8000`

API documentation:
`http://127.0.0.1:8000/docs`

