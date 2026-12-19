
from fastapi import FastAPI

from app.core.config import settings
from app.auth.routes import router as auth_router
from app.organizations.routes import router as organizations_router
from app.clinical.routes import router as clinical_router
from app.decision_support.routes import router as decision_support_router
from app.consultations.routes import router as consultations_router
from app.referrals.routes import router as referrals_router
from app.notifications.routes import router as notifications_router
from app.sync.routes import router as sync_router
from app.audit.routes import router as audit_router

app = FastAPI(
    title=settings.APP_NAME,
    description="Emergency clinical referral coordination platform",
    version="1.0.0",
    debug=settings.DEBUG,
)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(organizations_router, prefix="/api/v1")
app.include_router(clinical_router, prefix="/api/v1")
app.include_router(decision_support_router, prefix="/api/v1")
app.include_router(consultations_router, prefix="/api/v1")
app.include_router(referrals_router, prefix="/api/v1")
app.include_router(notifications_router, prefix="/api/v1")
app.include_router(sync_router, prefix="/api/v1")
app.include_router(audit_router, prefix="/api/v1")


@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
    }
