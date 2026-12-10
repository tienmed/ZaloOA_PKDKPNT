"""QR Code generation & auto-request-phone-on-follow service for clinic reception standees."""

from __future__ import annotations

import base64
import io
import re
import unicodedata
import uuid
from typing import Any

import segno
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AppSetting, OAFollowerCandidate
from app.services.google_sheet_service import push_event_to_google_sheet
from app.services.zalo_client import send_oa_cs_message, send_request_user_info
from app.time_utils import format_vn_datetime, now_vn_naive

SETTING_AUTO_REQUEST = "auto_request_info_on_follow"
SETTING_REQUEST_TITLE = "follow_request_title"
SETTING_REQUEST_SUBTITLE = "follow_request_subtitle"
SETTING_STANDEE_HEADLINE = "qr_standee_headline"
SETTING_STANDEE_SUBTEXT = "qr_standee_subtext"

DEFAULT_STANDEE_HEADLINE = "QUÉT MÃ QUAN TÂM ZALO OA PHÒNG KHÁM"
DEFAULT_STANDEE_SUBTEXT = (
    "Nhận lịch hẹn khám, kết quả xét nghiệm & hỗ trợ CSKH miễn phí (0đ) ngay trên Zalo."
)


def _normalize_vn_name(name: str) -> str:
    raw = unicodedata.normalize("NFD", (name or "").strip().lower())
    raw = "".join(ch for ch in raw if unicodedata.category(ch) != "Mn")
    raw = raw.replace("đ", "d")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", raw)).strip()


def build_zalo_oa_url(oa_id: str | None = None) -> str:
    """Return the canonical Zalo OA follow URL for QR scanning."""
    effective_id = (oa_id or settings.zalo_oa_id or "").strip()
    return f"https://zalo.me/{effective_id}"


def _read_settings_map(db: Session) -> dict[str, AppSetting]:
    rows = db.scalars(
        select(AppSetting).where(
            AppSetting.key.in_(
                [
                    SETTING_AUTO_REQUEST,
                    SETTING_REQUEST_TITLE,
                    SETTING_REQUEST_SUBTITLE,
                    SETTING_STANDEE_HEADLINE,
                    SETTING_STANDEE_SUBTEXT,
                ]
            )
        )
    ).all()
    return {row.key: row for row in rows}


def render_qr_bytes(
    oa_id: str | None = None,
    fmt: str = "png",
    scale: int = 10,
) -> tuple[bytes, str, str]:
    """Generate high-error-correction QR code bytes (PNG or SVG) for the clinic Zalo OA."""
    effective_id = (oa_id or settings.zalo_oa_id or "oa").strip()
    url = build_zalo_oa_url(effective_id)
    clamped_scale = max(4, min(int(scale or 10), 20))
    qr = segno.make(url, error="h")
    buf = io.BytesIO()
    norm_fmt = (fmt or "png").strip().lower()
    if norm_fmt == "svg":
        qr.save(buf, kind="svg", scale=clamped_scale, border=3, dark="#0f172a", light="#ffffff", xmldecl=False)
        return buf.getvalue(), "image/svg+xml", f"zalo-oa-qr-{effective_id}.svg"
    qr.save(buf, kind="png", scale=clamped_scale, border=3, dark="#0f172a", light="#ffffff")
    return buf.getvalue(), "image/png", f"zalo-oa-qr-{effective_id}.png"


def get_qr_follow_config(db: Session) -> dict[str, Any]:
    """Return current QR Standee & auto-request-phone-on-follow configuration plus inline SVG preview."""
    stored = _read_settings_map(db)

    if SETTING_AUTO_REQUEST in stored:
        auto_req = stored[SETTING_AUTO_REQUEST].value.strip().lower() in {"1", "true", "yes", "on"}
    else:
        auto_req = bool(settings.zalo_auto_request_info_on_follow)

    req_title = (
        stored[SETTING_REQUEST_TITLE].value.strip()
        if SETTING_REQUEST_TITLE in stored and stored[SETTING_REQUEST_TITLE].value.strip()
        else settings.zalo_follow_request_title
    )
    req_subtitle = (
        stored[SETTING_REQUEST_SUBTITLE].value.strip()
        if SETTING_REQUEST_SUBTITLE in stored and stored[SETTING_REQUEST_SUBTITLE].value.strip()
        else settings.zalo_follow_request_subtitle
    )
    standee_headline = (
        stored[SETTING_STANDEE_HEADLINE].value.strip()
        if SETTING_STANDEE_HEADLINE in stored and stored[SETTING_STANDEE_HEADLINE].value.strip()
        else DEFAULT_STANDEE_HEADLINE
    )
    standee_subtext = (
        stored[SETTING_STANDEE_SUBTEXT].value.strip()
        if SETTING_STANDEE_SUBTEXT in stored and stored[SETTING_STANDEE_SUBTEXT].value.strip()
        else DEFAULT_STANDEE_SUBTEXT
    )

    latest_dt = max((row.updated_at for row in stored.values() if row.updated_at), default=None)
    svg_bytes, _, _ = render_qr_bytes(settings.zalo_oa_id, fmt="svg", scale=8)
    svg_b64 = base64.b64encode(svg_bytes).decode("ascii")

    return {
        "oa_id": settings.zalo_oa_id,
        "oa_name": settings.zalo_oa_name,
        "facility_name": settings.zalo_facility_name,
        "hotline": settings.zalo_hotline,
        "zalo_mode": settings.zalo_mode,
        "zalo_url": build_zalo_oa_url(settings.zalo_oa_id),
        "auto_request_info_on_follow": auto_req,
        "follow_request_title": req_title,
        "follow_request_subtitle": req_subtitle,
        "qr_standee_headline": standee_headline,
        "qr_standee_subtext": standee_subtext,
        "qr_svg_data_uri": f"data:image/svg+xml;base64,{svg_b64}",
        "updated_at_vn": format_vn_datetime(latest_dt) if latest_dt else "",
    }


def _upsert_setting(db: Session, key: str, value: str, updated_by: str) -> None:
    row = db.get(AppSetting, key)
    now_vn = now_vn_naive()
    if row is None:
        db.add(AppSetting(key=key, value=value, updated_by=updated_by, updated_at=now_vn))
    else:
        row.value = value
        row.updated_by = updated_by
        row.updated_at = now_vn


def update_qr_follow_config(
    db: Session,
    *,
    auto_request_info_on_follow: bool,
    follow_request_title: str,
    follow_request_subtitle: str,
    qr_standee_headline: str,
    qr_standee_subtext: str,
    updated_by: str = "admin",
) -> dict[str, Any]:
    """Persist QR Standee & auto-request-phone settings."""
    _upsert_setting(db, SETTING_AUTO_REQUEST, "true" if auto_request_info_on_follow else "false", updated_by)
    _upsert_setting(
        db,
        SETTING_REQUEST_TITLE,
        follow_request_title.strip() or settings.zalo_follow_request_title,
        updated_by,
    )
    _upsert_setting(
        db,
        SETTING_REQUEST_SUBTITLE,
        follow_request_subtitle.strip() or settings.zalo_follow_request_subtitle,
        updated_by,
    )
    _upsert_setting(
        db,
        SETTING_STANDEE_HEADLINE,
        qr_standee_headline.strip() or DEFAULT_STANDEE_HEADLINE,
        updated_by,
    )
    _upsert_setting(
        db,
        SETTING_STANDEE_SUBTEXT,
        qr_standee_subtext.strip() or DEFAULT_STANDEE_SUBTEXT,
        updated_by,
    )
    db.commit()
    return get_qr_follow_config(db)


def handle_follow_event(
    db: Session,
    *,
    zalo_user_id: str,
    sender_name: str,
    access_token: str = "",
) -> dict[str, Any]:
    """Process Zalo OA 'follow' event: send welcome message + auto-request phone card if enabled."""
    cfg = get_qr_follow_config(db)
    now_vn = now_vn_naive()

    welcome_text = (
        f"Chào mừng Quý khách đã quan tâm {settings.zalo_oa_name} ({settings.zalo_facility_name})! "
        f"Quý khách có thể nhắn tin trực tiếp để hỏi giờ khám, thủ tục BHYT, tra cứu kết quả KSK "
        f"hoặc gõ 'gặp nhân viên' để kết nối CSKH. Hotline: {settings.zalo_hotline}."
    )
    cs_send = send_oa_cs_message(zalo_user_id, welcome_text, access_token)

    effective_uid = (zalo_user_id or "").strip() or f"z_follow_{uuid.uuid4().hex[:8]}"
    effective_name = (sender_name or "").strip() or f"Zalo User {effective_uid[-4:]}"
    candidate = db.scalar(
        select(OAFollowerCandidate).where(OAFollowerCandidate.zalo_user_id == effective_uid)
    )
    if candidate is None:
        candidate = OAFollowerCandidate(
            zalo_user_id=effective_uid,
            display_name=effective_name,
            normalized_name=_normalize_vn_name(effective_name),
            match_status="unmatched",
            match_reason="Vừa bấm Quan tâm OA (chờ chia sẻ SĐT Zalo)",
            synced_at=now_vn,
        )
        db.add(candidate)
    else:
        if effective_name and not candidate.display_name:
            candidate.display_name = effective_name
            candidate.normalized_name = _normalize_vn_name(effective_name)
        candidate.synced_at = now_vn

    request_info_send: dict[str, Any] | None = None
    auto_req_enabled = bool(cfg["auto_request_info_on_follow"])
    if auto_req_enabled:
        request_info_send = send_request_user_info(
            zalo_user_id=effective_uid,
            title=cfg["follow_request_title"],
            subtitle=cfg["follow_request_subtitle"],
            access_token=access_token,
        )
        if request_info_send.get("ok"):
            candidate.info_requested_at = now_vn

    db.commit()
    db.refresh(candidate)

    sheet_sync = push_event_to_google_sheet(
        event_type="follow",
        zalo_user_id=effective_uid,
        display_name=effective_name,
        phone=candidate.shared_phone or "",
        patient_code=candidate.matched_patient_code or "",
        match_status=candidate.match_status,
        note="Khách vừa bấm Quan tâm OA" + (" (đã gửi thẻ xin SĐT)" if auto_req_enabled else ""),
    )

    return {
        "ok": True,
        "event_name": "follow",
        "zalo_mode": settings.zalo_mode,
        "zalo_user_id": effective_uid,
        "reply_text": welcome_text,
        "cs_send": cs_send,
        "auto_request_info": auto_req_enabled,
        "request_info_title": cfg["follow_request_title"] if auto_req_enabled else None,
        "request_info_subtitle": cfg["follow_request_subtitle"] if auto_req_enabled else None,
        "request_info_send": request_info_send,
        "google_sheet_sync": sheet_sync,
        "candidate_id": candidate.id,
        "received_at_vn": format_vn_datetime(now_vn),
    }
