# Refer-or-Retain – Frontend

## Project Overview
Refer-or-Retain is an emergency-care coordination application designed to support communication between doctors, neurosurgeons, and receiving hospitals during road-accident emergencies.

The frontend provides role-based dashboards and interfaces for patient registration, clinical assessment, specialist consultation, hospital coordination, and transfer tracking.

## Technology Stack
- React.js
- Vite
- JavaScript
- HTML
- CSS
- Axios
- React Router
- Leaflet / OpenStreetMap

## Frontend Responsibilities

1. **Authentication Interface**
   - Login page.
   - Role-based navigation.
   - Access to relevant dashboards.

2. **Doctor Dashboard**
   - Register emergency cases.
   - Enter patient details and clinical observations.
   - View assessment results.
   - Upload CT scan images.
   - Initiate specialist consultation.

3. **Neurosurgeon Dashboard**
   - View consultation requests.
   - Access relevant patient case information.
   - Accept or reject consultation requests.
   - Respond to transfer coordination requests.

4. **Receiving Hospital Dashboard**
   - View incoming patient transfer requests.
   - Update available resources manually.
   - Confirm transfer-related information.

5. **Administrator Dashboard**
   - Manage users and roles.
   - View system activity.
   - Monitor case coordination.

6. **Notifications Interface**
   - Display consultation requests.
   - Show response status.
   - Display escalation alerts and timers.

7. **Map and Route Interface**
   - Display hospital locations.
   - Show available routes.
   - Present estimated travel information.

8. **Offline Support**
   - Provide a Progressive Web App (PWA) interface.
   - Support selected offline operations.
   - Synchronize eligible stored information after reconnection.

## Planned Application Flow

```text
User Login
    |
    v
Role Identification
    |
    v
Role-Based Dashboard
    |
    v
Doctor Registers Patient
    |
    v
Clinical Information Entry
    |
    v
Assessment and CT Upload
    |
    v
Specialist Consultation Request
    |
    v
Neurosurgeon Response
    |
    v
Hospital Coordination
    |
    v
Transfer Tracking
    |
    v
Case Status and Records
```

## Project Structure

```text
frontend/
│
├── public/
│
├── src/
│   ├── components/
│   ├── pages/
│   ├── services/
│   ├── assets/
│   │
│   ├── App.jsx
│   ├── main.jsx
│   └── index.css
│
├── package.json
├── index.html
└── vite.config.js
```

## Running the Frontend

```bash
cd frontend

npm install

npm run dev
```

The development server will display a local URL, usually:

`http://localhost:5173`

Open the URL in your browser to access the application.

## Backend Integration
The frontend communicates with the FastAPI backend through REST APIs.

- Axios is used for API requests.
- React Router manages navigation.
- API service files organize backend communication.
- Backend URL and configuration are maintained separately.

During initial development, mock data may be used to build and test interfaces before backend integration.

## Development Notes
- Maintain reusable React components.
- Keep pages organized by user role.
- Validate form inputs.
- Display loading, success, and error states.
- Clearly label simulated information with a `SIMULATED` indicator.
- Do not store sensitive patient information unnecessarily.
- Ensure that the interface does not present automated assessments as final medical decisions.

## Development Status
This project is under active development. Frontend pages, API integration, and application features will be updated as implementation progresses.
