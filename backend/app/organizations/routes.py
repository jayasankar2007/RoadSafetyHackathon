
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.permissions import require_roles
from app.database.session import get_db
from app.organizations import service
from app.organizations.schemas import (
    DistrictCreate,
    DistrictResponse,
    HospitalCreate,
    HospitalResponse,
    HospitalMembershipCreate,
    DistrictMembershipCreate,
    HospitalCapacityUpdate,
)

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.post(
    "/districts",
    response_model=DistrictResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_district(
    payload: DistrictCreate,
    db: Session = Depends(get_db),
    _admin=Depends(require_roles("admin")),
):
    try:
        return service.create_district(db, payload.model_dump())
    except service.OrganizationConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/districts", response_model=list[DistrictResponse])
def get_districts(
    db: Session = Depends(get_db),
    _user=Depends(
        require_roles(
            "admin",
            "district_coordinator",
            "duty_doctor",
            "neurosurgeon",
            "receiving_hospital",
        )
    ),
):
    return service.list_districts(db)


@router.post(
    "/hospitals",
    response_model=HospitalResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_hospital(
    payload: HospitalCreate,
    db: Session = Depends(get_db),
    _admin=Depends(require_roles("admin")),
):
    try:
        return service.create_hospital(db, payload.model_dump())
    except service.OrganizationNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except service.OrganizationConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/hospitals", response_model=list[HospitalResponse])
def get_hospitals(
    district_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    _user=Depends(
        require_roles(
            "admin",
            "district_coordinator",
            "duty_doctor",
            "neurosurgeon",
            "receiving_hospital",
        )
    ),
):
    return service.list_hospitals(db, district_id)


@router.post("/hospital-memberships", status_code=201)
def add_hospital_membership(
    payload: HospitalMembershipCreate,
    db: Session = Depends(get_db),
    _admin=Depends(require_roles("admin")),
):
    try:
        membership = service.assign_hospital_membership(
            db, payload.model_dump()
        )
        return {"id": str(membership.id), "status": "assigned"}
    except service.OrganizationNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except service.OrganizationConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/district-memberships", status_code=201)
def add_district_membership(
    payload: DistrictMembershipCreate,
    db: Session = Depends(get_db),
    _admin=Depends(require_roles("admin")),
):
    try:
        membership = service.assign_district_membership(
            db, payload.model_dump()
        )
        return {"id": str(membership.id), "status": "assigned"}
    except service.OrganizationNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except service.OrganizationConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except service.InvalidOrganizationAssignment as exc:
        raise HTTPException(status_code=400, detail=str(exc))



@router.patch("/hospitals/{hospital_id}/capacity",
              response_model=HospitalResponse)
def update_hospital_capacity(
    hospital_id: UUID,
    payload: HospitalCapacityUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(
        "receiving_hospital", "district_coordinator", "admin")),
):
    """Hospital staff update CT, theatre and ICU availability by hand."""
    from datetime import datetime, timezone

    from fastapi import HTTPException
    from sqlalchemy import select

    from app.auth.service import get_user_roles
    from app.organizations.models import Hospital, HospitalMembership

    hospital = db.get(Hospital, hospital_id)
    if hospital is None:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    roles = set(get_user_roles(db, current_user.id))
    if not roles & {"district_coordinator", "admin"}:
        member = db.scalar(select(HospitalMembership).where(
            HospitalMembership.user_id == current_user.id,
            HospitalMembership.hospital_id == hospital_id,
            HospitalMembership.is_active.is_(True)))
        if member is None:
            raise HTTPException(status_code=403,
                                detail="You can only update your own hospital.")
    hospital.ct_available = payload.ct_available
    hospital.ot_available = payload.ot_available
    hospital.icu_beds_available = payload.icu_beds_available
    hospital.capacity_updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(hospital)
    return hospital


@router.get("/my-hospitals", response_model=list[HospitalResponse])
def get_my_hospitals(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(
        "admin", "district_coordinator", "duty_doctor", "neurosurgeon",
        "receiving_hospital")),
):
    """Hospitals where the signed-in user is an active member."""
    from sqlalchemy import select

    from app.organizations.models import Hospital, HospitalMembership

    return db.scalars(
        select(Hospital).join(
            HospitalMembership, HospitalMembership.hospital_id == Hospital.id)
        .where(HospitalMembership.user_id == current_user.id,
               HospitalMembership.is_active.is_(True))).all()
