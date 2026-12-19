from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.permissions import require_roles
from app.database.session import get_db

from app.audit.schemas import AuditLogResponse
from app.audit.service import list_audit_logs


router = APIRouter(
    prefix="/audit",
    tags=["Audit Logs"],
)


@router.get(
    "/logs",
    response_model=list[AuditLogResponse],
)
def get_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    action: str | None = None,
    entity_type: str | None = None,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("admin")),
):
    return list_audit_logs(
        db=db,
        limit=limit,
        offset=offset,
        action=action,
        entity_type=entity_type,
    )