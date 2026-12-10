"""CSKH Handover and Low-Rating ticket management endpoints."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import settings
from app.database import get_db
from app.models import HandoverTicket, OATokenState, User
from app.schemas import HandoverReplyRequest, HandoverResolveRequest
from app.services.chatbot_service import serialize_ticket
from app.services.zalo_client import send_oa_cs_message
from app.time_utils import format_vn_datetime, now_vn_naive

router = APIRouter(prefix="/api/handover", tags=["Handover"])


@router.get("")
def list_handover_tickets(
    status_filter: str = Query(default="all", alias="status"),
    ticket_type: str = Query(default="all"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, list[dict[str, Any]]]:
    _ = user
    stmt = select(HandoverTicket)
    if status_filter in {"open", "resolved"}:
        stmt = stmt.where(HandoverTicket.status == status_filter)
    if ticket_type in {"handover", "low_rating"}:
        stmt = stmt.where(HandoverTicket.ticket_type == ticket_type)

    rows = db.scalars(stmt.order_by(HandoverTicket.id.desc())).all()
    return {"items": [serialize_ticket(t) for t in rows]}


@router.post("/{ticket_id}/reply")
def reply_handover_ticket(
    ticket_id: int,
    body: HandoverReplyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(HandoverTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiếu hỗ trợ")

    token_state = db.scalar(select(OATokenState).where(OATokenState.oa_id == settings.zalo_oa_id))
    access_token = token_state.access_token if token_state else ""
    cs_res = send_oa_cs_message(ticket.zalo_user_id, body.message.strip(), access_token)

    try:
        messages = json.loads(ticket.messages_json or "[]")
    except json.JSONDecodeError:
        messages = []

    now = now_vn_naive()
    messages.append(
        {
            "sender": f"cskh:{user.username}",
            "text": body.message.strip(),
            "created_at_vn": format_vn_datetime(now),
            "zalo_mode": cs_res.get("zalo_mode", settings.zalo_mode),
            "delivery_ok": bool(cs_res.get("ok")),
        }
    )
    ticket.messages_json = json.dumps(messages, ensure_ascii=False)
    ticket.assigned_to = user.username
    ticket.updated_at = now
    db.commit()
    db.refresh(ticket)
    return serialize_ticket(ticket)


@router.post("/{ticket_id}/resolve")
def resolve_handover_ticket(
    ticket_id: int,
    body: HandoverResolveRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(HandoverTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiếu hỗ trợ")

    now = now_vn_naive()
    ticket.status = "resolved"
    ticket.assigned_to = ticket.assigned_to or user.username
    if body.resolution_note is not None:
        ticket.resolution_note = body.resolution_note.strip()
    ticket.resolved_at = now
    ticket.updated_at = now
    db.commit()
    db.refresh(ticket)
    return serialize_ticket(ticket)
