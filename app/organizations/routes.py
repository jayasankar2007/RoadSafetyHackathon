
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
