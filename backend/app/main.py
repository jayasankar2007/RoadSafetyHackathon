
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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

logger = logging.getLogger("refer_or_retain")


async def escalation_loop() -> None:
    """Every ESCALATION_CHECK_SECONDS, escalate unanswered specialist requests."""
    from app.consultations.watch import process_overdue_watches
    from app.consultations.workflow import process_overdue
    from app.database.connection import SessionLocal

    def run_once() -> dict:
        with SessionLocal() as db:
            result = process_overdue(db)
            result.update(process_overdue_watches(db))
            return result

    while True:
        await asyncio.sleep(settings.ESCALATION_CHECK_SECONDS)
        try:
            result = await asyncio.to_thread(run_once)
            if result["timed_out"] or result["overdue"]:
                logger.info("Escalation check: %s", result)
        except Exception:  # keep the timer alive whatever happens
            logger.exception("Escalation check failed")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = None
    if settings.ESCALATION_ENABLED:
        task = asyncio.create_task(escalation_loop())
    yield
    if task is not None:
        task.cancel()


app = FastAPI(
    title=settings.APP_NAME,
    description="Emergency clinical referral coordination platform",
    version="1.0.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",")
                   if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
