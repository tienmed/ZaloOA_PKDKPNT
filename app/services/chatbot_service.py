"""Medical Chatbot, FAQ matcher, Tier-1 Local AI orchestration, and CSKH Handover service."""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import FAQItem, HandoverTicket
from app.services.ai_local import generate_local_medical_reply
from app.services.google_sheet_service import push_event_to_google_sheet
from app.services.mapping_service import handle_user_submit_info
from app.services.oa_direct_service import touch_patient_interaction, upsert_patient_link
from app.time_utils import format_vn_datetime, now_vn_naive

VN_PHONE_REGEX = re.compile(r"(?<!\d)(?:0|\+?84)(?:3|5|7|8|9)\d{8}(?!\d)")
PATIENT_CODE_REGEX = re.compile(r"\b(?:BN|HS)[A-Z0-9\-_]{2,20}\b", re.IGNORECASE)
OA_LINK_KEYWORDS = ("lien ket", "lk", "sdt", "so dien thoai", "ho so", "ket qua")

HANDOVER_KEYWORDS = (
    "gap nhan vien",
    "tu van vien",
    "cskh",
    "khieu nai",
    "phan nan",
    "noi chuyen voi nguoi",
    "nhan vien tu van",
    "ho tro truc tiep",
    "bac si tu van",
    "cap cuu",
    "khan cap",
)

URGENT_KEYWORDS = ("cap cuu", "khan cap", "khieu nai", "dau nguc", "kho tho")


def _normalize_vi(text: str) -> str:
    """Lowercase and strip Vietnamese diacritics for robust keyword matching."""
    text = (text or "").replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def _match_faq(db: Session, user_text: str) -> FAQItem | None:
    norm_text = _normalize_vi(user_text)
    if not norm_text:
        return None

    faqs = db.scalars(
        select(FAQItem).where(FAQItem.is_active.is_(True)).order_by(FAQItem.sort_order.asc(), FAQItem.id.asc())
    ).all()

    best_faq: FAQItem | None = None
    best_score = 0

    user_tokens = set(re.findall(r"[a-z0-9]+", norm_text))

    for faq in faqs:
        score = 0
        raw_keywords = [kw.strip() for kw in (faq.keywords or "").split(",") if kw.strip()]
        for kw in raw_keywords:
            norm_kw = _normalize_vi(kw)
            if norm_kw and norm_kw in norm_text:
                score += 10 + len(norm_kw.split())

        q_tokens = set(re.findall(r"[a-z0-9]+", _normalize_vi(faq.question)))
        overlap = len(user_tokens & q_tokens)
        if overlap >= 3:
            score += overlap * 2

        if score > best_score:
            best_score = score
            best_faq = faq

    return best_faq if best_score >= 10 else None


def _append_ticket_message(ticket: HandoverTicket, sender: str, text: str) -> None:
    try:
        msgs = json.loads(ticket.messages_json or "[]")
    except json.JSONDecodeError:
        msgs = []
    msgs.append(
        {
            "sender": sender,
            "text": text,
            "created_at_vn": format_vn_datetime(now_vn_naive()),
        }
    )
    ticket.messages_json = json.dumps(msgs, ensure_ascii=False)
    ticket.updated_at = now_vn_naive()


def create_or_update_handover_ticket(
    db: Session,
    zalo_user_id: str,
    sender_name: str,
    message_text: str,
    ticket_type: str = "handover",
    priority: str = "normal",
    rating_stars: int | None = None,
) -> HandoverTicket:
    """Create a new open ticket or append to an existing open ticket for the same user & type."""
    existing = db.scalar(
        select(HandoverTicket).where(
            HandoverTicket.zalo_user_id == zalo_user_id,
            HandoverTicket.ticket_type == ticket_type,
            HandoverTicket.status == "open",
        )
    )
    now = now_vn_naive()
    if existing is not None:
        existing.last_user_message = message_text or existing.last_user_message
        if priority == "high":
            existing.priority = "high"
        if rating_stars is not None:
            existing.rating_stars = rating_stars
        _append_ticket_message(existing, "patient", message_text or f"Đánh giá {rating_stars} sao")
        db.commit()
        db.refresh(existing)
        return existing

    initial_msg = [
        {
            "sender": "patient",
            "text": message_text or (f"Đánh giá {rating_stars} sao" if rating_stars else "Yêu cầu hỗ trợ CSKH"),
            "created_at_vn": format_vn_datetime(now),
        }
    ]
    ticket = HandoverTicket(
        zalo_user_id=zalo_user_id,
        sender_name=sender_name or "Khách hàng Zalo",
        ticket_type=ticket_type,
        priority=priority,
        status="open",
        rating_stars=rating_stars,
        last_user_message=message_text or (f"Đánh giá {rating_stars} sao" if rating_stars else ""),
        messages_json=json.dumps(initial_msg, ensure_ascii=False),
        created_at=now,
        updated_at=now,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


def serialize_ticket(ticket: HandoverTicket) -> dict[str, Any]:
    try:
        messages = json.loads(ticket.messages_json or "[]")
    except json.JSONDecodeError:
        messages = []
    return {
        "id": ticket.id,
        "zalo_user_id": ticket.zalo_user_id,
        "sender_name": ticket.sender_name,
        "ticket_type": ticket.ticket_type,
        "priority": ticket.priority,
        "status": ticket.status,
        "rating_stars": ticket.rating_stars,
        "last_user_message": ticket.last_user_message,
        "messages": messages,
        "assigned_to": ticket.assigned_to,
        "resolution_note": ticket.resolution_note,
        "created_at_vn": format_vn_datetime(ticket.created_at),
        "updated_at_vn": format_vn_datetime(ticket.updated_at),
        "resolved_at_vn": format_vn_datetime(ticket.resolved_at) if ticket.resolved_at else None,
    }


def process_incoming_message(
    db: Session,
    zalo_user_id: str,
    sender_name: str,
    text: str,
    rating_stars: int | None = None,
) -> dict[str, Any]:
    """
    Full medical chatbot decision pipeline:
    1. Low rating (1-3 stars) -> Auto-create HIGH priority 'low_rating' ticket
    2. Explicit CSKH / urgent keywords -> Auto-create 'handover' ticket
    3. Active FAQ match (0đ) -> Instant accurate answer
    4. Tier-1 Local AI (0đ) -> Static Medical Fallback
    """
    now = now_vn_naive()
    clean_text = (text or "").strip()

    # Always refresh 48h free interaction window if patient is already linked
    touch_patient_interaction(db, zalo_user_id)

    # 1. Low rating handling (1-3 stars)
    if rating_stars is not None and 1 <= rating_stars <= 3:
        ticket = create_or_update_handover_ticket(
            db=db,
            zalo_user_id=zalo_user_id,
            sender_name=sender_name,
            message_text=clean_text or f"Bệnh nhân đánh giá {rating_stars}/5 sao",
            ticket_type="low_rating",
            priority="high",
            rating_stars=rating_stars,
        )
        reply = (
            f"{settings.zalo_facility_name} thành thật xin lỗi Quý khách vì trải nghiệm chưa trọn vẹn "
            f"({rating_stars}/5 sao). Yêu cầu của Quý khách đã được ghi nhận ưu tiên cao (Mã #{ticket.id}) "
            f"và chuyển ngay đến Trưởng bộ phận CSKH liên hệ hỗ trợ sớm nhất. "
            f"Hotline hỗ trợ nhanh: {settings.zalo_hotline}."
        )
        _append_ticket_message(ticket, "bot", reply)
        db.commit()
        return {
            "reply_text": reply,
            "source": "low_rating_escalation",
            "handover_ticket_id": ticket.id,
            "created_at_vn": format_vn_datetime(now),
        }

    # Positive rating (4-5 stars) without question
    if rating_stars is not None and rating_stars >= 4 and not clean_text:
        return {
            "reply_text": (
                f"Cảm ơn Quý khách đã đánh giá {rating_stars}/5 sao cho {settings.zalo_facility_name}! "
                f"Kính chúc Quý khách và gia đình thật nhiều sức khỏe."
            ),
            "source": "positive_rating",
            "handover_ticket_id": None,
            "created_at_vn": format_vn_datetime(now),
        }

    norm_text = _normalize_vi(clean_text)

    # 2. Explicit CSKH handover or urgent keywords
    if any(kw in norm_text for kw in HANDOVER_KEYWORDS):
        is_urgent = any(kw in norm_text for kw in URGENT_KEYWORDS)
        ticket = create_or_update_handover_ticket(
            db=db,
            zalo_user_id=zalo_user_id,
            sender_name=sender_name,
            message_text=clean_text,
            ticket_type="handover",
            priority="high" if is_urgent else "normal",
        )
        reply = (
            f"Yêu cầu kết nối nhân viên CSKH của Quý khách đã được tiếp nhận (Mã #{ticket.id}). "
            f"Nhân viên {settings.zalo_facility_name} sẽ phản hồi trực tiếp trong ít phút. "
            f"Trường hợp khẩn cấp, xin vui lòng gọi ngay Hotline {settings.zalo_hotline}."
        )
        _append_ticket_message(ticket, "bot", reply)
        db.commit()
        return {
            "reply_text": reply,
            "source": "handover_created",
            "handover_ticket_id": ticket.id,
            "created_at_vn": format_vn_datetime(now),
        }

    # 2b. Auto-link patient phone & optional patient_code (BN.../HS...) to Zalo OA
    phone_match = VN_PHONE_REGEX.search(clean_text)
    if phone_match is not None:
        raw_phone = phone_match.group(0)
        code_match = PATIENT_CODE_REGEX.search(clean_text)
        extracted_code = code_match.group(0).upper() if code_match else None

        has_link_keyword = any(kw in norm_text for kw in OA_LINK_KEYWORDS)
        remainder = clean_text.replace(raw_phone, " ")
        if code_match:
            remainder = remainder.replace(code_match.group(0), " ")
        remainder_alnum = re.sub(r"[^a-zA-Z0-9]+", "", remainder)
        is_phone_or_code_only = len(remainder_alnum) == 0

        if has_link_keyword or is_phone_or_code_only:
            link = upsert_patient_link(
                db=db,
                zalo_user_id=zalo_user_id,
                phone=raw_phone,
                patient_code=extracted_code,
                display_name=sender_name,
                is_follower=True,
                touch_interaction=True,
            )
            code_note = f" (Mã hồ sơ: {link.patient_code})" if link.patient_code else ""
            reply = (
                f"Đã liên kết thành công hồ sơ bệnh nhân với SĐT {link.phone}{code_note} "
                f"vào {settings.zalo_oa_name}. Từ nay Quý khách sẽ nhận thông báo lịch khám và "
                f"kết quả trực tiếp qua Zalo OA miễn phí."
            )
            return {
                "reply_text": reply,
                "source": "oa_link",
                "handover_ticket_id": None,
                "created_at_vn": format_vn_datetime(now),
            }

    # 3. FAQ match (0đ)
    matched_faq = _match_faq(db, clean_text)
    if matched_faq is not None:
        return {
            "reply_text": matched_faq.answer,
            "source": "faq",
            "handover_ticket_id": None,
            "created_at_vn": format_vn_datetime(now),
        }

    # 4. Tier-1 Local AI (0đ) -> Static Medical Fallback
    active_faqs = db.scalars(select(FAQItem).where(FAQItem.is_active.is_(True)).limit(6)).all()
    faq_context = "\n".join(f"- {f.question}: {f.answer}" for f in active_faqs)
    ai_res = generate_local_medical_reply(clean_text, faq_context=faq_context)
    return {
        "reply_text": ai_res["reply_text"],
        "source": ai_res["source"],
        "handover_ticket_id": None,
        "created_at_vn": format_vn_datetime(now),
    }


def handle_webhook_user_submit_info(
    db: Session,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Handle Zalo OA Webhook event_name == 'user_submit_info' (Tier 2 auto-mapping)."""
    now = now_vn_naive()
    sender = payload.get("sender") or payload.get("follower") or {}
    zalo_user_id = str(sender.get("id") or payload.get("user_id") or "").strip()
    info = payload.get("info") or {}
    raw_phone = str(info.get("phone") or "").strip()
    info_name = str(info.get("name") or sender.get("name") or payload.get("sender_name") or "").strip() or None

    if not zalo_user_id or not raw_phone:
        return {
            "reply_text": (
                f"Chưa nhận được số điện thoại hợp lệ từ thẻ chia sẻ thông tin. "
                f"Quý khách vui lòng nhắn trực tiếp Số điện thoại cho {settings.zalo_oa_name} để liên kết hồ sơ."
            ),
            "source": "user_submit_info_invalid",
            "handover_ticket_id": None,
            "mapping": None,
            "created_at_vn": format_vn_datetime(now),
        }

    try:
        mapping_res = handle_user_submit_info(
            db=db,
            zalo_user_id=zalo_user_id,
            phone=raw_phone,
            name=info_name,
        )
    except ValueError as exc:
        return {
            "reply_text": (
                f"Không thể xác thực số điện thoại ({exc}). "
                f"Quý khách vui lòng kiểm tra lại và nhắn SĐT Việt Nam hợp lệ cho {settings.zalo_oa_name}."
            ),
            "source": "user_submit_info_invalid",
            "handover_ticket_id": None,
            "mapping": None,
            "created_at_vn": format_vn_datetime(now),
        }

    code_note = f" (Mã hồ sơ: {mapping_res['patient_code']})" if mapping_res.get("patient_code") else ""
    sheet_sync = push_event_to_google_sheet(
        event_type="user_submit_info",
        zalo_user_id=zalo_user_id,
        display_name=info_name or mapping_res.get("display_name") or "",
        phone=str(mapping_res.get("phone") or ""),
        patient_code=str(mapping_res.get("patient_code") or ""),
        match_status=str(mapping_res.get("match_status") or "auto_mapped_phone"),
        note="Khách đã bấm Chia sẻ SĐT Zalo",
    )
    reply = (
        f"Cảm ơn Quý khách đã chia sẻ thông tin! Đã liên kết thành công hồ sơ bệnh nhân "
        f"với SĐT {mapping_res['phone']}{code_note} vào {settings.zalo_oa_name}. "
        f"Từ nay Quý khách sẽ nhận thông báo lịch khám và kết quả trực tiếp qua Zalo OA miễn phí."
    )
    return {
        "reply_text": reply,
        "source": "user_submit_info",
        "handover_ticket_id": None,
        "mapping": mapping_res,
        "google_sheet_sync": sheet_sync,
        "created_at_vn": format_vn_datetime(now),
    }
