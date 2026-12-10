"""SQLAlchemy ORM models for Zalo OA Gateway."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.time_utils import now_vn_naive


class User(Base):
    """Internal dashboard user (admin or cskh)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="cskh")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_vn_naive)


class ZNSLog(Base):
    """Audit log and idempotency ledger for every ZNS send attempt."""

    __tablename__ = "zns_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    template_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    template_id: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    template_data_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    status: Mapped[str] = mapped_column(String(24), index=True, nullable=False)  # sent | failed | blocked
    zalo_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="sandbox")
    message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    cost_vnd: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True, nullable=False, default=now_vn_naive)


class FAQItem(Base):
    """Medical FAQ knowledge base for fast 0đ chatbot answers."""

    __tablename__ = "faq_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="Chung")
    question: Mapped[str] = mapped_column(String(255), nullable=False)
    keywords: Mapped[str] = mapped_column(Text, nullable=False, default="")
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_vn_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_vn_naive, onupdate=now_vn_naive)


class HandoverTicket(Base):
    """CSKH handover and low-rating (1-3 stars) escalation tickets."""

    __tablename__ = "handover_tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zalo_user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    sender_name: Mapped[str] = mapped_column(String(128), nullable=False, default="Khách hàng Zalo")
    ticket_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="handover")  # handover | low_rating
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")  # normal | high
    status: Mapped[str] = mapped_column(String(24), index=True, nullable=False, default="open")  # open | resolved
    rating_stars: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_user_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    messages_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    assigned_to: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True, nullable=False, default=now_vn_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_vn_naive, onupdate=now_vn_naive)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CustomerTag(Base):
    """CRM segmentation tags for Zalo OA followers/patients."""

    __tablename__ = "customer_tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zalo_user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    customer_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    tag_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_vn_naive)


class OATokenState(Base):
    """Persisted Zalo OA OAuth v4 token state."""

    __tablename__ = "oa_token_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    oa_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    oa_name: Mapped[str] = mapped_column(String(128), nullable=False)
    access_token: Mapped[str] = mapped_column(Text, nullable=False, default="")
    refresh_token: Mapped[str] = mapped_column(Text, nullable=False, default="")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="sandbox_active")
    auto_refresh_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PatientOALink(Base):
    """Mapping between a patient's phone/HIS code and their Zalo OA user_id."""

    __tablename__ = "patient_oa_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zalo_user_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    patient_code: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    is_follower: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_interaction_at: Mapped[datetime | None] = mapped_column(DateTime, index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_vn_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_vn_naive, onupdate=now_vn_naive)


class OAMessageLog(Base):
    """Audit log and idempotency ledger for direct Zalo OA API v3.0 messages."""

    __tablename__ = "oa_message_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    zalo_user_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(24), index=True, nullable=True)
    patient_code: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    recipient_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    channel_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    delivery_strategy: Mapped[str] = mapped_column(String(32), nullable=False, default="oa_only")
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    zalo_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="sandbox")
    message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    cost_vnd: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True, nullable=False, default=now_vn_naive)


class HISPatientRecord(Base):
    """Synchronized HIS/EMR patient directory for 3-tier Zalo OA auto-mapping."""

    __tablename__ = "his_patients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    department: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    last_visit_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_vn_naive, onupdate=now_vn_naive)


class OAFollowerCandidate(Base):
    """Zalo OA follower candidates synced for 3-tier HIS auto-mapping & CSKH confirmation."""

    __tablename__ = "oa_follower_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zalo_user_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    normalized_name: Mapped[str] = mapped_column(String(128), index=True, nullable=False, default="")
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    shared_phone: Mapped[str | None] = mapped_column(String(24), index=True, nullable=True)
    oa_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    match_status: Mapped[str] = mapped_column(
        String(32),
        index=True,
        nullable=False,
        default="unmatched",
    )  # auto_mapped_phone | suggested_name | unmatched | confirmed | ignored
    matched_patient_code: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    matched_patient_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    matched_patient_phone: Mapped[str | None] = mapped_column(String(24), nullable=True)
    match_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    match_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    info_requested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_vn_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_vn_naive, onupdate=now_vn_naive)


class AppSetting(Base):
    """Runtime key-value configuration persisted in DB (e.g. QR standee & follow auto-request)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_vn_naive, onupdate=now_vn_naive)
