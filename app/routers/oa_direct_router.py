"""Direct Zalo OA API v3.0 endpoints: patient links management, direct send (Dashboard & HIS), and logs."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, verify_his_api_key
from app.database import get_db
from app.models import OAMessageLog, PatientOALink, User
from app.schemas import (
    OADirectSendRequest,
    OADirectSendResponse,
    PatientOALinkCreate,
    PatientOALinkOut,
)
from app.services.oa_direct_service import (
    send_direct_oa_message,
    serialize_oa_message_log,
    serialize_patient_link,
    upsert_patient_link,
)

router = APIRouter(tags=["OA Direct v3.0"])


@router.get("/api/oa-direct/links")
def list_patient_oa_links(
    q: str = Query(default=""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    stmt = select(PatientOALink)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                PatientOALink.zalo_user_id.ilike(like),
                PatientOALink.phone.ilike(like),
                PatientOALink.patient_code.ilike(like),
                PatientOALink.display_name.ilike(like),
            )
        )
    rows = db.scalars(stmt.order_by(PatientOALink.id.desc())).all()
    return {"items": [serialize_patient_link(r) for r in rows]}


@router.post("/api/oa-direct/links", response_model=PatientOALinkOut)
def create_or_update_patient_oa_link(
    body: PatientOALinkCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PatientOALinkOut:
    _ = user
    try:
        link = upsert_patient_link(
            db=db,
            zalo_user_id=body.zalo_user_id,
            phone=body.phone,
            patient_code=body.patient_code,
            display_name=body.display_name,
            is_follower=body.is_follower,
            touch_interaction=True,
        )
        return PatientOALinkOut(**serialize_patient_link(link))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.delete("/api/oa-direct/links/{link_id}")
def delete_patient_oa_link(
    link_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    link = db.get(PatientOALink, link_id)
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy liên kết Zalo OA")
    db.delete(link)
    db.commit()
    return {"ok": True}


@router.post("/api/oa-direct/send", response_model=OADirectSendResponse)
def dashboard_send_oa_direct(
    body: OADirectSendRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OADirectSendResponse:
    try:
        res = send_direct_oa_message(db=db, req=body, created_by=user.username)
        return OADirectSendResponse(**res)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/api/his/oa/send", response_model=OADirectSendResponse)
def his_send_oa_direct(
    body: OADirectSendRequest,
    caller: str = Depends(verify_his_api_key),
    db: Session = Depends(get_db),
) -> OADirectSendResponse:
    try:
        res = send_direct_oa_message(db=db, req=body, created_by=caller)
        return OADirectSendResponse(**res)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/api/oa-direct/logs")
def list_oa_direct_logs(
    status_filter: str = Query(default="", alias="status"),
    channel_type: str = Query(default=""),
    q: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    stmt = select(OAMessageLog)
    count_stmt = select(func.count(OAMessageLog.id))

    if status_filter.strip():
        stmt = stmt.where(OAMessageLog.status == status_filter.strip())
        count_stmt = count_stmt.where(OAMessageLog.status == status_filter.strip())
    if channel_type.strip():
        stmt = stmt.where(OAMessageLog.channel_type == channel_type.strip())
        count_stmt = count_stmt.where(OAMessageLog.channel_type == channel_type.strip())
    if q.strip():
        like = f"%{q.strip()}%"
        cond = or_(
            OAMessageLog.zalo_user_id.ilike(like),
            OAMessageLog.phone.ilike(like),
            OAMessageLog.patient_code.ilike(like),
            OAMessageLog.recipient_name.ilike(like),
            OAMessageLog.idempotency_key.ilike(like),
            OAMessageLog.message_id.ilike(like),
            OAMessageLog.message.ilike(like),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(stmt.order_by(OAMessageLog.id.desc()).limit(limit)).all()
    return {"items": [serialize_oa_message_log(r) for r in rows], "total": total}
