"""Zalo OA Follower Sync & 3-Tier HIS Patient Auto-Mapping endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, verify_his_api_key
from app.database import get_db
from app.models import HISPatientRecord, OAFollowerCandidate, User
from app.schemas import (
    CandidateConfirmRequest,
    FollowerCandidateOut,
    FollowerSyncResponse,
    HISPatientSyncRequest,
    MappingSummaryOut,
)
from app.services.mapping_service import (
    build_his_patients_template_xlsx,
    confirm_candidate_mapping,
    get_mapping_summary,
    ignore_candidate,
    import_his_patients_file,
    request_follower_info,
    serialize_candidate,
    serialize_his_patient,
    sync_followers_and_automap,
    sync_his_patients,
)

router = APIRouter(tags=["Follower Sync & HIS Auto-Mapping"])

VALID_CANDIDATE_STATUSES = {
    "all",
    "auto_mapped_phone",
    "suggested_name",
    "unmatched",
    "confirmed",
    "ignored",
}


@router.get("/api/mapping/summary", response_model=MappingSummaryOut)
def mapping_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MappingSummaryOut:
    _ = user
    return MappingSummaryOut(**get_mapping_summary(db))


@router.get("/api/mapping/his-patients")
def list_his_patients(
    q: str = Query(default=""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    stmt = select(HISPatientRecord)
    count_stmt = select(func.count(HISPatientRecord.id))

    if q.strip():
        like = f"%{q.strip()}%"
        cond = or_(
            HISPatientRecord.patient_code.ilike(like),
            HISPatientRecord.full_name.ilike(like),
            HISPatientRecord.normalized_name.ilike(like),
            HISPatientRecord.phone.ilike(like),
            HISPatientRecord.department.ilike(like),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(stmt.order_by(HISPatientRecord.id.desc())).all()
    return {"items": [serialize_his_patient(r) for r in rows], "total": total}


@router.post("/api/his/patients/sync")
def his_sync_patients(
    body: HISPatientSyncRequest,
    caller: str = Depends(verify_his_api_key),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    _ = caller
    try:
        return sync_his_patients(db, [p.model_dump() for p in body.patients])
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/api/mapping/his-patients/sync")
def dashboard_sync_his_patients(
    body: HISPatientSyncRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    _ = user
    try:
        return sync_his_patients(db, [p.model_dump() for p in body.patients])
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/api/mapping/his-patients/import")
async def import_his_patients(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    _ = user
    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File tải lên rỗng")
    try:
        return import_his_patients_file(db, file.filename or "his_patients.xlsx", content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/api/mapping/his-patients/template-xlsx")
def download_his_patients_template(
    user: User = Depends(get_current_user),
) -> Response:
    _ = user
    xlsx_bytes = build_his_patients_template_xlsx()
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="his_patients_template.xlsx"'},
    )


@router.post("/api/mapping/sync-followers", response_model=FollowerSyncResponse)
def sync_followers(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowerSyncResponse:
    _ = user
    res = sync_followers_and_automap(db)
    return FollowerSyncResponse(**res)


@router.get("/api/mapping/candidates")
def list_follower_candidates(
    status_filter: str = Query(default="all", alias="status"),
    q: str = Query(default=""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    clean_status = (status_filter or "all").strip().lower()
    if clean_status not in VALID_CANDIDATE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Trạng thái lọc không hợp lệ: {status_filter}",
        )

    stmt = select(OAFollowerCandidate)
    count_stmt = select(func.count(OAFollowerCandidate.id))

    if clean_status != "all":
        stmt = stmt.where(OAFollowerCandidate.match_status == clean_status)
        count_stmt = count_stmt.where(OAFollowerCandidate.match_status == clean_status)

    if q.strip():
        like = f"%{q.strip()}%"
        cond = or_(
            OAFollowerCandidate.zalo_user_id.ilike(like),
            OAFollowerCandidate.display_name.ilike(like),
            OAFollowerCandidate.normalized_name.ilike(like),
            OAFollowerCandidate.shared_phone.ilike(like),
            OAFollowerCandidate.matched_patient_code.ilike(like),
            OAFollowerCandidate.matched_patient_name.ilike(like),
            OAFollowerCandidate.matched_patient_phone.ilike(like),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(OAFollowerCandidate.match_score.desc(), OAFollowerCandidate.id.desc())
    ).all()
    return {"items": [serialize_candidate(r) for r in rows], "total": total}


@router.post("/api/mapping/candidates/{candidate_id}/confirm", response_model=FollowerCandidateOut)
def confirm_candidate(
    candidate_id: int,
    body: CandidateConfirmRequest | None = Body(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowerCandidateOut:
    _ = user
    try:
        candidate = confirm_candidate_mapping(
            db=db,
            candidate_id=candidate_id,
            patient_code=body.patient_code if body else None,
            phone=body.phone if body else None,
        )
        return FollowerCandidateOut(**serialize_candidate(candidate))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/api/mapping/candidates/{candidate_id}/request-info")
def request_candidate_info(
    candidate_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    try:
        return request_follower_info(db=db, candidate_id=candidate_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/api/mapping/candidates/{candidate_id}/ignore", response_model=FollowerCandidateOut)
def ignore_follower_candidate(
    candidate_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowerCandidateOut:
    _ = user
    try:
        candidate = ignore_candidate(db=db, candidate_id=candidate_id)
        return FollowerCandidateOut(**serialize_candidate(candidate))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
