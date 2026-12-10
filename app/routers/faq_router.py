"""FAQ CRUD and Tier-1 AI Local Health endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_admin
from app.database import get_db
from app.models import FAQItem, User
from app.schemas import FAQCreateRequest, FAQUpdateRequest
from app.services.ai_local import check_ai_local_health
from app.time_utils import format_vn_datetime, now_vn_naive

router = APIRouter(tags=["FAQ & AI Local"])


def _serialize_faq(item: FAQItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "category": item.category,
        "question": item.question,
        "keywords": item.keywords,
        "answer": item.answer,
        "is_active": item.is_active,
        "sort_order": item.sort_order,
        "created_at_vn": format_vn_datetime(item.created_at),
        "updated_at_vn": format_vn_datetime(item.updated_at),
    }


@router.get("/api/faqs")
def list_faqs(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, list[dict[str, Any]]]:
    _ = user
    rows = db.scalars(select(FAQItem).order_by(FAQItem.sort_order.asc(), FAQItem.id.asc())).all()
    return {"items": [_serialize_faq(r) for r in rows]}


@router.post("/api/faqs", status_code=status.HTTP_201_CREATED)
def create_faq(
    body: FAQCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    now = now_vn_naive()
    item = FAQItem(
        category=body.category.strip(),
        question=body.question.strip(),
        keywords=body.keywords.strip(),
        answer=body.answer.strip(),
        is_active=body.is_active,
        sort_order=body.sort_order,
        created_at=now,
        updated_at=now,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _serialize_faq(item)


@router.put("/api/faqs/{faq_id}")
def update_faq(
    faq_id: int,
    body: FAQUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = user
    item = db.get(FAQItem, faq_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy FAQ")

    if body.category is not None:
        item.category = body.category.strip()
    if body.question is not None:
        item.question = body.question.strip()
    if body.keywords is not None:
        item.keywords = body.keywords.strip()
    if body.answer is not None:
        item.answer = body.answer.strip()
    if body.is_active is not None:
        item.is_active = body.is_active
    if body.sort_order is not None:
        item.sort_order = body.sort_order
    item.updated_at = now_vn_naive()

    db.commit()
    db.refresh(item)
    return _serialize_faq(item)


@router.delete("/api/faqs/{faq_id}")
def delete_faq(
    faq_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ = admin
    item = db.get(FAQItem, faq_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy FAQ")
    db.delete(item)
    db.commit()
    return {"ok": True, "deleted_id": faq_id}


@router.get("/api/ai-local/health")
def ai_local_health(user: User = Depends(get_current_user)) -> dict[str, Any]:
    _ = user
    return check_ai_local_health()
