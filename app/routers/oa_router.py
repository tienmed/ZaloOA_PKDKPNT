"""OA Token Status, Dashboard Summary, and Customer Tags CRM endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_admin
from app.config import settings
from app.database import get_db
from app.models import CustomerTag, FAQItem, HandoverTicket, OATokenState, User, ZNSLog
from app.schemas import QRFollowConfigUpdate, QRFollowSimulateRequest, TagCreateRequest
from app.services.chatbot_service import handle_webhook_user_submit_info
from app.services.qr_service import (
    get_qr_follow_config,
    handle_follow_event,
    render_qr_bytes,
    update_qr_follow_config,
)
from app.services.zalo_client import check_production_preflight, mask_token, refresh_oa_oauth_token
from app.services.zns_service import get_budget_summary
from app.time_utils import format_vn_datetime, now_vn_naive

router = APIRouter(tags=["OA, Dashboard & CRM Tags"])


def _serialize_oa_status(token_state: OATokenState | None) -> dict[str, Any]:
    preflight = check_production_preflight()
    if token_state is None:
        token_info = {
            "status": "unconfigured",
            "masked_access_token": "(chưa khởi tạo)",
            "expires_at_vn": "",
            "last_refreshed_vn": "",
            "auto_refresh_enabled": True,
        }
    else:
        token_info = {
            "status": token_state.status,
            "masked_access_token": mask_token(token_state.access_token),
            "expires_at_vn": format_vn_datetime(token_state.expires_at),
            "last_refreshed_vn": format_vn_datetime(token_state.last_refreshed_at),
            "auto_refresh_enabled": token_state.auto_refresh_enabled,
        }

    return {
        "oa_id": settings.zalo_oa_id,
        "oa_name": settings.zalo_oa_name,
        "zalo_mode": settings.zalo_mode,
        "preflight": preflight,
        "token": token_info,
    }


@router.get("/api/dashboard/summary")
def dashboard_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    zns_total = int(db.scalar(select(func.count(ZNSLog.id))) or 0)
    zns_sent = int(db.scalar(select(func.count(ZNSLog.id)).where(ZNSLog.status == "sent")) or 0)
    zns_failed = int(
        db.scalar(select(func.count(ZNSLog.id)).where(ZNSLog.status.in_(["failed", "blocked"]))) or 0
    )
    handover_open = int(
        db.scalar(
            select(func.count(HandoverTicket.id)).where(
                HandoverTicket.status == "open",
                HandoverTicket.ticket_type == "handover",
            )
        )
        or 0
    )
    low_rating_open = int(
        db.scalar(
            select(func.count(HandoverTicket.id)).where(
                HandoverTicket.status == "open",
                HandoverTicket.ticket_type == "low_rating",
            )
        )
        or 0
    )
    faqs_active = int(db.scalar(select(func.count(FAQItem.id)).where(FAQItem.is_active.is_(True))) or 0)
    tags_total = int(db.scalar(select(func.count(CustomerTag.id))) or 0)

    return {
        "zalo_mode": settings.zalo_mode,
        "oa_id": settings.zalo_oa_id,
        "oa_name": settings.zalo_oa_name,
        "facility_name": settings.zalo_facility_name,
        "preflight": check_production_preflight(),
        "budget": get_budget_summary(db),
        "counts": {
            "zns_total": zns_total,
            "zns_sent": zns_sent,
            "zns_failed": zns_failed,
            "handover_open": handover_open,
            "low_rating_open": low_rating_open,
            "faqs_active": faqs_active,
            "tags_total": tags_total,
        },
        "server_time_vn": format_vn_datetime(now_vn_naive()),
    }


@router.get("/api/oa/status")
def get_oa_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    token_state = db.scalar(select(OATokenState).where(OATokenState.oa_id == settings.zalo_oa_id))
    return _serialize_oa_status(token_state)


@router.post("/api/oa/refresh-token")
def refresh_oa_token(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = admin
    token_state = db.scalar(select(OATokenState).where(OATokenState.oa_id == settings.zalo_oa_id))
    if token_state is None:
        token_state = OATokenState(
            oa_id=settings.zalo_oa_id,
            oa_name=settings.zalo_oa_name,
            access_token="",
            refresh_token=settings.zalo_initial_refresh_token,
            status="unconfigured",
            auto_refresh_enabled=True,
        )
        db.add(token_state)
        db.flush()

    res = refresh_oa_oauth_token(token_state.refresh_token)
    if not res.get("ok"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": res.get("error_code"),
                "error_message": res.get("error_message"),
                "missing_env": res.get("missing_env", []),
            },
        )

    token_state.access_token = res["access_token"]
    token_state.refresh_token = res["refresh_token"]
    token_state.expires_at = res["expires_at"]
    token_state.last_refreshed_at = res["last_refreshed_at"]
    token_state.status = res["status"]
    db.commit()
    db.refresh(token_state)
    return _serialize_oa_status(token_state)


@router.get("/api/oa/qr-config")
def get_oa_qr_config(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    return get_qr_follow_config(db)


@router.put("/api/oa/qr-config")
def put_oa_qr_config(
    body: QRFollowConfigUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return update_qr_follow_config(
        db,
        auto_request_info_on_follow=body.auto_request_info_on_follow,
        follow_request_title=body.follow_request_title,
        follow_request_subtitle=body.follow_request_subtitle,
        qr_standee_headline=body.qr_standee_headline,
        qr_standee_subtext=body.qr_standee_subtext,
        updated_by=admin.username,
    )


@router.get("/api/oa/qr-image")
def download_oa_qr_image(
    format: str = Query(default="png", pattern="^(png|svg)$"),
    scale: int = Query(default=12, ge=4, le=20),
    download: bool = Query(default=True),
    user: User = Depends(get_current_user),
) -> Response:
    _ = user
    content, media_type, filename = render_qr_bytes(settings.zalo_oa_id, fmt=format, scale=scale)
    headers: dict[str, str] = {"Cache-Control": "no-store"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return Response(content=content, media_type=media_type, headers=headers)


@router.post("/api/oa/qr-simulate-follow")
def simulate_qr_follow_flow(
    body: QRFollowSimulateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Simulate a customer scanning the clinic QR, clicking Follow, and optionally sharing their Zalo phone."""
    _ = user
    token_state = db.scalar(select(OATokenState).where(OATokenState.oa_id == settings.zalo_oa_id))
    access_token = token_state.access_token if token_state else ""
    uid = body.zalo_user_id.strip() or f"z_qr_sim_{uuid.uuid4().hex[:8]}"
    name = body.sender_name.strip() or "Khách hàng quét QR"

    follow_result = handle_follow_event(
        db=db,
        zalo_user_id=uid,
        sender_name=name,
        access_token=access_token,
    )

    submit_result: dict[str, Any] | None = None
    if body.simulate_phone and body.simulate_phone.strip():
        submit_result = handle_webhook_user_submit_info(
            db=db,
            payload={
                "event_name": "user_submit_info",
                "sender": {"id": uid, "name": name},
                "info": {
                    "name": name,
                    "phone": body.simulate_phone.strip(),
                },
            },
        )

    return {
        "ok": True,
        "zalo_user_id": uid,
        "sender_name": name,
        "step1_follow": follow_result,
        "step2_share_phone": submit_result,
    }


def _serialize_tag(tag: CustomerTag) -> dict[str, Any]:
    return {
        "id": tag.id,
        "zalo_user_id": tag.zalo_user_id,
        "customer_name": tag.customer_name,
        "phone": tag.phone,
        "tag_name": tag.tag_name,
        "note": tag.note,
        "created_by": tag.created_by,
        "created_at_vn": format_vn_datetime(tag.created_at),
    }


@router.get("/api/tags")
def list_tags(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, list[dict[str, Any]]]:
    _ = user
    rows = db.scalars(select(CustomerTag).order_by(CustomerTag.id.desc())).all()
    return {"items": [_serialize_tag(r) for r in rows]}


@router.post("/api/tags", status_code=status.HTTP_201_CREATED)
def create_tag(
    body: TagCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    tag = CustomerTag(
        zalo_user_id=body.zalo_user_id.strip(),
        customer_name=body.customer_name.strip(),
        phone=body.phone.strip(),
        tag_name=body.tag_name.strip(),
        note=body.note.strip(),
        created_by=user.username,
        created_at=now_vn_naive(),
    )
    db.add(tag)
    db.commit()
    db.refresh(tag)
    return _serialize_tag(tag)


@router.delete("/api/tags/{tag_id}")
def delete_tag(
    tag_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    tag = db.get(CustomerTag, tag_id)
    if tag is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy nhãn khách hàng")
    db.delete(tag)
    db.commit()
    return {"ok": True, "deleted_id": tag_id}
