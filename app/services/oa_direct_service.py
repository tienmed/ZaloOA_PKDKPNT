"""Direct Zalo OA API v3.0 messaging service (CS 0đ within 48h, Transaction, Promotion, optional ZNS fallback)."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import OAMessageLog, OATokenState, PatientOALink
from app.schemas import OADirectSendRequest
from app.services.zalo_client import (
    check_oa_direct_preflight,
    send_oa_cs_message,
    send_oa_promotion_message,
    send_oa_transaction_message,
)
from app.services.zns_service import normalize_vn_phone, send_zns_message
from app.time_utils import format_vn_datetime, now_vn_naive

UNLINKED_ERROR_MESSAGE = (
    "Bệnh nhân chưa liên kết Zalo OA. Vui lòng hướng dẫn quét QR OA "
    "https://zalo.me/251005438065116569 và nhắn SĐT để liên kết."
)


def is_within_48h(link: PatientOALink) -> bool:
    """Return True if the patient interacted with the OA within the last 48 hours (free CS window)."""
    if link.last_interaction_at is None:
        return False
    delta = now_vn_naive() - link.last_interaction_at
    return delta <= timedelta(hours=48)


def upsert_patient_link(
    db: Session,
    zalo_user_id: str,
    phone: str,
    patient_code: str | None = None,
    display_name: str | None = None,
    is_follower: bool = True,
    touch_interaction: bool = True,
) -> PatientOALink:
    """Create or update a patient's Zalo OA link with normalized Vietnamese phone (84xxx)."""
    uid = (zalo_user_id or "").strip()
    if not uid:
        raise ValueError("zalo_user_id không được để trống")

    normalized_phone = normalize_vn_phone(phone)
    clean_code = (patient_code or "").strip() or None
    clean_name = (display_name or "").strip()
    now = now_vn_naive()

    existing = db.scalar(select(PatientOALink).where(PatientOALink.zalo_user_id == uid))
    if existing is not None:
        existing.phone = normalized_phone
        if clean_code is not None:
            existing.patient_code = clean_code
        if clean_name:
            existing.display_name = clean_name
        existing.is_follower = bool(is_follower)
        if touch_interaction:
            existing.last_interaction_at = now
        existing.updated_at = now
        db.commit()
        db.refresh(existing)
        return existing

    link = PatientOALink(
        zalo_user_id=uid,
        phone=normalized_phone,
        patient_code=clean_code,
        display_name=clean_name or f"Bệnh nhân {normalized_phone[-4:]}",
        is_follower=bool(is_follower),
        last_interaction_at=now if touch_interaction else None,
        created_at=now,
        updated_at=now,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return link


def touch_patient_interaction(
    db: Session,
    zalo_user_id: str,
    is_follower: bool | None = None,
) -> PatientOALink | None:
    """Refresh last_interaction_at for an existing PatientOALink to extend the 48h free CS window."""
    uid = (zalo_user_id or "").strip()
    if not uid:
        return None
    link = db.scalar(select(PatientOALink).where(PatientOALink.zalo_user_id == uid))
    if link is None:
        return None
    now = now_vn_naive()
    link.last_interaction_at = now
    link.updated_at = now
    if is_follower is not None:
        link.is_follower = bool(is_follower)
    db.commit()
    db.refresh(link)
    return link


def serialize_patient_link(link: PatientOALink) -> dict[str, Any]:
    return {
        "id": link.id,
        "zalo_user_id": link.zalo_user_id,
        "phone": link.phone,
        "patient_code": link.patient_code,
        "display_name": link.display_name,
        "is_follower": link.is_follower,
        "within_48h_free": is_within_48h(link),
        "last_interaction_vn": format_vn_datetime(link.last_interaction_at) if link.last_interaction_at else None,
        "created_at_vn": format_vn_datetime(link.created_at),
    }


def serialize_oa_message_log(log: OAMessageLog) -> dict[str, Any]:
    return {
        "id": log.id,
        "idempotency_key": log.idempotency_key,
        "zalo_user_id": log.zalo_user_id,
        "phone": log.phone,
        "patient_code": log.patient_code,
        "recipient_name": log.recipient_name,
        "channel_type": log.channel_type,
        "delivery_strategy": log.delivery_strategy,
        "title": log.title,
        "message": log.message,
        "status": log.status,
        "zalo_mode": log.zalo_mode,
        "message_id": log.message_id,
        "cost_vnd": log.cost_vnd,
        "error_code": log.error_code,
        "error_message": log.error_message,
        "created_by": log.created_by,
        "created_at_vn": format_vn_datetime(log.created_at),
    }


def _find_patient_link(
    db: Session,
    zalo_user_id: str | None,
    normalized_phone: str | None,
    patient_code: str | None,
) -> PatientOALink | None:
    if zalo_user_id and zalo_user_id.strip():
        found = db.scalar(select(PatientOALink).where(PatientOALink.zalo_user_id == zalo_user_id.strip()))
        if found is not None:
            return found

    if normalized_phone:
        found = db.scalar(
            select(PatientOALink)
            .where(PatientOALink.phone == normalized_phone)
            .order_by(PatientOALink.last_interaction_at.desc(), PatientOALink.id.desc())
        )
        if found is not None:
            return found

    if patient_code and patient_code.strip():
        code_upper = patient_code.strip().upper()
        found = db.scalar(
            select(PatientOALink)
            .where(func.upper(PatientOALink.patient_code) == code_upper)
            .order_by(PatientOALink.last_interaction_at.desc(), PatientOALink.id.desc())
        )
        if found is not None:
            return found

    return None


def _get_current_oa_access_token(db: Session) -> str:
    token_state = db.scalar(select(OATokenState).where(OATokenState.oa_id == settings.zalo_oa_id))
    return token_state.access_token if token_state else ""


def send_direct_oa_message(
    db: Session,
    req: OADirectSendRequest,
    created_by: str = "system",
) -> dict[str, Any]:
    """
    Send a message directly via Zalo OA API v3.0 (CS 0đ within 48h, Transaction, or Promotion),
    with optional ZNS fallback when delivery_strategy == 'oa_then_zns'.
    """
    idem_key = (req.idempotency_key or "").strip() or f"oa_{uuid.uuid4().hex[:16]}"

    # 1. Idempotency check
    existing = db.scalar(select(OAMessageLog).where(OAMessageLog.idempotency_key == idem_key))
    if existing is not None:
        return {
            "id": existing.id,
            "status": existing.status,
            "channel_used": existing.channel_type,
            "delivery_strategy": existing.delivery_strategy,
            "zalo_mode": existing.zalo_mode,
            "zalo_user_id": existing.zalo_user_id,
            "phone": existing.phone,
            "recipient_name": existing.recipient_name,
            "message_id": existing.message_id,
            "cost_vnd": 0,
            "duplicate_skipped": True,
            "error_code": existing.error_code,
            "error_message": "Bỏ qua do trùng lặp idempotency_key (đã xử lý trước đó)",
            "created_at_vn": format_vn_datetime(existing.created_at),
        }

    # Validate & normalize phone if provided
    normalized_phone: str | None = None
    if req.phone and req.phone.strip():
        normalized_phone = normalize_vn_phone(req.phone)

    if not (req.zalo_user_id and req.zalo_user_id.strip()) and not normalized_phone and not (
        req.patient_code and req.patient_code.strip()
    ):
        raise ValueError("Cần cung cấp ít nhất một thông tin định danh: zalo_user_id, phone hoặc patient_code")

    link = _find_patient_link(
        db=db,
        zalo_user_id=req.zalo_user_id,
        normalized_phone=normalized_phone,
        patient_code=req.patient_code,
    )

    now = now_vn_naive()

    # 2. Patient not linked to Zalo OA
    if link is None:
        if req.delivery_strategy == "oa_then_zns" and normalized_phone:
            zns_res = send_zns_message(
                db=db,
                phone=normalized_phone,
                template_type="appointment",
                template_data={
                    "patient_name": (req.patient_code or "Quý khách").strip(),
                    "title": (req.title or f"Thông báo từ {settings.zalo_facility_name}").strip(),
                    "message": req.message,
                },
                idempotency_key=f"zns_fb_{idem_key}",
                created_by=created_by,
            )
            log_status = "fallback_zns" if zns_res.get("status") == "sent" else "failed"
            log = OAMessageLog(
                idempotency_key=idem_key,
                zalo_user_id=req.zalo_user_id,
                phone=normalized_phone,
                patient_code=req.patient_code,
                recipient_name=None,
                channel_type="zns_fallback",
                delivery_strategy=req.delivery_strategy,
                title=req.title,
                message=req.message,
                status=log_status,
                zalo_mode=str(zns_res.get("zalo_mode") or settings.zalo_mode),
                message_id=zns_res.get("message_id"),
                cost_vnd=int(zns_res.get("cost_vnd") or 0),
                error_code=zns_res.get("error_code"),
                error_message=zns_res.get("error_message"),
                created_by=created_by,
                created_at=now,
            )
            db.add(log)
            db.commit()
            db.refresh(log)
            return {
                "id": log.id,
                "status": log.status,
                "channel_used": log.channel_type,
                "delivery_strategy": log.delivery_strategy,
                "zalo_mode": log.zalo_mode,
                "zalo_user_id": log.zalo_user_id,
                "phone": log.phone,
                "recipient_name": log.recipient_name,
                "message_id": log.message_id,
                "cost_vnd": log.cost_vnd,
                "duplicate_skipped": False,
                "error_code": log.error_code,
                "error_message": log.error_message,
                "created_at_vn": format_vn_datetime(log.created_at),
            }

        # Default oa_only (or oa_then_zns without phone)
        log = OAMessageLog(
            idempotency_key=idem_key,
            zalo_user_id=req.zalo_user_id,
            phone=normalized_phone,
            patient_code=req.patient_code,
            recipient_name=None,
            channel_type="oa_none",
            delivery_strategy=req.delivery_strategy,
            title=req.title,
            message=req.message,
            status="unlinked",
            zalo_mode=settings.zalo_mode,
            message_id=None,
            cost_vnd=0,
            error_code="PATIENT_NOT_LINKED_OA",
            error_message=UNLINKED_ERROR_MESSAGE,
            created_by=created_by,
            created_at=now,
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return {
            "id": log.id,
            "status": log.status,
            "channel_used": log.channel_type,
            "delivery_strategy": log.delivery_strategy,
            "zalo_mode": log.zalo_mode,
            "zalo_user_id": log.zalo_user_id,
            "phone": log.phone,
            "recipient_name": log.recipient_name,
            "message_id": None,
            "cost_vnd": 0,
            "duplicate_skipped": False,
            "error_code": log.error_code,
            "error_message": log.error_message,
            "created_at_vn": format_vn_datetime(log.created_at),
        }

    # 3. Patient linked -> determine channel
    if req.channel_type == "auto":
        channel_used = "oa_cs" if is_within_48h(link) else "oa_transaction"
    else:
        channel_used = req.channel_type

    # Production pre-flight check for OA Direct
    if settings.zalo_mode == "production":
        preflight = check_oa_direct_preflight()
        if not preflight["ready_for_oa_direct"]:
            missing_str = ", ".join(preflight["missing_env"])
            err_msg = f"BLOCKED_MISSING_ENV: Thiếu biến môi trường OA Direct production ({missing_str})"
            log = OAMessageLog(
                idempotency_key=idem_key,
                zalo_user_id=link.zalo_user_id,
                phone=link.phone,
                patient_code=link.patient_code,
                recipient_name=link.display_name,
                channel_type=channel_used,
                delivery_strategy=req.delivery_strategy,
                title=req.title,
                message=req.message,
                status="failed",
                zalo_mode="production",
                message_id=None,
                cost_vnd=0,
                error_code="BLOCKED_MISSING_ENV",
                error_message=err_msg,
                created_by=created_by,
                created_at=now,
            )
            db.add(log)
            db.commit()
            db.refresh(log)
            return {
                "id": log.id,
                "status": log.status,
                "channel_used": log.channel_type,
                "delivery_strategy": log.delivery_strategy,
                "zalo_mode": log.zalo_mode,
                "zalo_user_id": log.zalo_user_id,
                "phone": log.phone,
                "recipient_name": log.recipient_name,
                "message_id": None,
                "cost_vnd": 0,
                "duplicate_skipped": False,
                "error_code": log.error_code,
                "error_message": log.error_message,
                "created_at_vn": format_vn_datetime(log.created_at),
            }

    access_token = _get_current_oa_access_token(db)
    effective_title = (req.title or "").strip() or f"Thông báo từ {settings.zalo_facility_name}"

    if channel_used == "oa_cs":
        full_text = f"{req.title.strip()}\n{req.message}" if (req.title and req.title.strip()) else req.message
        send_res = send_oa_cs_message(
            zalo_user_id=link.zalo_user_id,
            text=full_text,
            access_token=access_token,
        )
    elif channel_used == "oa_promotion":
        send_res = send_oa_promotion_message(
            zalo_user_id=link.zalo_user_id,
            title=effective_title,
            content=req.message,
            access_token=access_token,
        )
    else:
        send_res = send_oa_transaction_message(
            zalo_user_id=link.zalo_user_id,
            title=effective_title,
            content=req.message,
            access_token=access_token,
        )

    is_ok = bool(send_res.get("ok"))
    final_status = "sent" if is_ok else "failed"

    log = OAMessageLog(
        idempotency_key=idem_key,
        zalo_user_id=link.zalo_user_id,
        phone=link.phone,
        patient_code=link.patient_code,
        recipient_name=link.display_name,
        channel_type=channel_used,
        delivery_strategy=req.delivery_strategy,
        title=req.title,
        message=req.message,
        status=final_status,
        zalo_mode=str(send_res.get("zalo_mode") or settings.zalo_mode),
        message_id=send_res.get("message_id"),
        cost_vnd=0,
        error_code=send_res.get("error_code"),
        error_message=send_res.get("error_message"),
        created_by=created_by,
        created_at=now,
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    return {
        "id": log.id,
        "status": log.status,
        "channel_used": log.channel_type,
        "delivery_strategy": log.delivery_strategy,
        "zalo_mode": log.zalo_mode,
        "zalo_user_id": log.zalo_user_id,
        "phone": log.phone,
        "recipient_name": log.recipient_name,
        "message_id": log.message_id,
        "cost_vnd": log.cost_vnd,
        "duplicate_skipped": False,
        "error_code": log.error_code,
        "error_message": log.error_message,
        "created_at_vn": format_vn_datetime(log.created_at),
    }
