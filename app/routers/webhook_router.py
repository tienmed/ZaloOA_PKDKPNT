"""Zalo OA Webhook endpoint and internal Chatbot Simulator endpoint."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user, verify_zalo_webhook_signature
from app.config import settings
from app.database import get_db
from app.models import OATokenState, User
from app.schemas import ChatbotSimulateRequest, ChatbotSimulateResponse
from app.services.chatbot_service import handle_webhook_user_submit_info, process_incoming_message
from app.services.qr_service import handle_follow_event
from app.services.zalo_client import send_oa_cs_message
from app.time_utils import format_vn_datetime, now_vn_naive

router = APIRouter(tags=["Webhook & Chatbot"])


@router.get("/api/zalo/webhook")
def zalo_webhook_health_ping() -> dict[str, Any]:
    """Respond HTTP 200 OK to Zalo Developers Webhook URL reachability checks."""
    return {
        "ok": True,
        "status": "ready",
        "oa_id": settings.zalo_oa_id,
        "received_at_vn": format_vn_datetime(now_vn_naive()),
    }


@router.post("/api/zalo/webhook")
async def zalo_webhook(
    request: Request,
    x_zevent_signature: str | None = Header(default=None, alias="X-ZEvent-Signature"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_body = await request.body()
    if not raw_body or not raw_body.strip():
        return {
            "ok": True,
            "event_name": "ping",
            "received_at_vn": format_vn_datetime(now_vn_naive()),
        }
    try:
        payload: dict[str, Any] = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="JSON payload không hợp lệ") from exc

    event_name = str(payload.get("event_name") or "").strip()
    handled_events = {"follow", "user_feedback", "user_submit_info", "user_send_text"}
    if event_name not in handled_events:
        return {
            "ok": True,
            "event_name": event_name or "ping",
            "received_at_vn": format_vn_datetime(now_vn_naive()),
        }

    if not settings.zalo_webhook_secret:
        # Allow Zalo Developers initial URL reachability check before ZALO_WEBHOOK_SECRET is configured,
        # without executing any business logic or side effects.
        return {
            "ok": True,
            "event_name": "bootstrap_ping",
            "warning": "ZALO_WEBHOOK_SECRET chưa được cấu hình trên server.",
            "received_at_vn": format_vn_datetime(now_vn_naive()),
        }

    if not verify_zalo_webhook_signature(raw_body, x_zevent_signature, payload):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Chữ ký X-ZEvent-Signature không hợp lệ")
    sender = payload.get("sender") or payload.get("follower") or {}
    zalo_user_id = str(sender.get("id") or payload.get("user_id") or "unknown_user")
    sender_name = str(sender.get("name") or payload.get("sender_name") or f"Zalo User {zalo_user_id[-4:]}")

    token_state = db.scalar(select(OATokenState).where(OATokenState.oa_id == settings.zalo_oa_id))
    access_token = token_state.access_token if token_state else ""

    if event_name == "follow":
        return handle_follow_event(
            db=db,
            zalo_user_id=zalo_user_id,
            sender_name=sender_name,
            access_token=access_token,
        )

    if event_name == "user_feedback":
        msg = payload.get("message") or payload.get("feedback") or {}
        raw_rate = msg.get("rate") or msg.get("rating") or payload.get("rating_stars") or 3
        try:
            rating_stars = int(raw_rate)
        except (TypeError, ValueError):
            rating_stars = 3
        note = str(msg.get("note") or msg.get("text") or "").strip()
        result = process_incoming_message(
            db=db,
            zalo_user_id=zalo_user_id,
            sender_name=sender_name,
            text=note,
            rating_stars=rating_stars,
        )
        send_res = send_oa_cs_message(zalo_user_id, result["reply_text"], access_token)
        return {
            "ok": True,
            "event_name": event_name,
            "zalo_mode": settings.zalo_mode,
            "rating_stars": rating_stars,
            **result,
            "cs_send": send_res,
        }

    if event_name == "user_submit_info":
        result = handle_webhook_user_submit_info(db=db, payload=payload)
        send_res = send_oa_cs_message(zalo_user_id, result["reply_text"], access_token)
        return {
            "ok": True,
            "event_name": event_name,
            "zalo_mode": settings.zalo_mode,
            **result,
            "cs_send": send_res,
        }

    if event_name == "user_send_text":
        msg = payload.get("message") or {}
        text = str(msg.get("text") or "").strip()
        result = process_incoming_message(
            db=db,
            zalo_user_id=zalo_user_id,
            sender_name=sender_name,
            text=text,
        )
        send_res = send_oa_cs_message(zalo_user_id, result["reply_text"], access_token)
        return {
            "ok": True,
            "event_name": event_name,
            "zalo_mode": settings.zalo_mode,
            **result,
            "cs_send": send_res,
        }

    return {
        "ok": True,
        "event_name": event_name or "ignored",
        "zalo_mode": settings.zalo_mode,
        "received_at_vn": format_vn_datetime(now_vn_naive()),
    }


@router.post("/api/chatbot/simulate", response_model=ChatbotSimulateResponse)
def simulate_chatbot(
    body: ChatbotSimulateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatbotSimulateResponse:
    _ = user
    result = process_incoming_message(
        db=db,
        zalo_user_id=body.zalo_user_id,
        sender_name=body.sender_name,
        text=body.text,
        rating_stars=body.rating_stars,
    )
    return ChatbotSimulateResponse(**result)
