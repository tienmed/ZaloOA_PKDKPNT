"""Pydantic request and response schemas for Zalo OA Gateway."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


# --- Auth ---
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class UserInfo(BaseModel):
    id: int
    username: str
    full_name: str
    role: str


class LoginResponse(BaseModel):
    token: str
    user: UserInfo


# --- ZNS ---
TemplateType = Literal["appointment", "result", "rating"]


class ZNSSendRequest(BaseModel):
    phone: str = Field(..., min_length=8, max_length=24)
    template_type: TemplateType
    template_data: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, max_length=128)


class ZNSSendResponse(BaseModel):
    id: int
    status: str
    zalo_mode: str
    message_id: str | None = None
    cost_vnd: int
    duplicate_skipped: bool = False
    error_code: str | None = None
    error_message: str | None = None
    created_at_vn: str


class ZNSLogItem(BaseModel):
    id: int
    idempotency_key: str
    phone: str
    template_type: str
    template_id: str
    template_data: dict[str, Any]
    status: str
    zalo_mode: str
    message_id: str | None = None
    cost_vnd: int
    error_code: str | None = None
    error_message: str | None = None
    created_by: str
    created_at_vn: str


class ZNSLogsResponse(BaseModel):
    items: list[ZNSLogItem]
    total: int


class ZNSImportResponse(BaseModel):
    total_rows: int
    sent_count: int
    duplicate_count: int
    failed_count: int
    total_cost_vnd: int
    items: list[dict[str, Any]]


# --- Chatbot & Handover ---
class ChatbotSimulateRequest(BaseModel):
    zalo_user_id: str = Field(..., min_length=1, max_length=128)
    sender_name: str = Field(default="Bệnh nhân Demo", max_length=128)
    text: str = Field(default="", max_length=2000)
    rating_stars: int | None = Field(default=None, ge=1, le=5)


class ChatbotSimulateResponse(BaseModel):
    reply_text: str
    source: str
    handover_ticket_id: int | None = None
    created_at_vn: str


class HandoverReplyRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)


class HandoverResolveRequest(BaseModel):
    resolution_note: str | None = Field(default=None, max_length=1000)


# --- FAQ ---
class FAQCreateRequest(BaseModel):
    category: str = Field(default="Chung", min_length=1, max_length=64)
    question: str = Field(..., min_length=2, max_length=255)
    keywords: str = Field(default="", max_length=1000)
    answer: str = Field(..., min_length=2, max_length=4000)
    is_active: bool = True
    sort_order: int = 0


class FAQUpdateRequest(BaseModel):
    category: str | None = Field(default=None, min_length=1, max_length=64)
    question: str | None = Field(default=None, min_length=2, max_length=255)
    keywords: str | None = Field(default=None, max_length=1000)
    answer: str | None = Field(default=None, min_length=2, max_length=4000)
    is_active: bool | None = None
    sort_order: int | None = None


# --- Tags ---
class TagCreateRequest(BaseModel):
    zalo_user_id: str = Field(..., min_length=1, max_length=128)
    customer_name: str = Field(default="", max_length=128)
    phone: str = Field(default="", max_length=24)
    tag_name: str = Field(..., min_length=1, max_length=64)
    note: str = Field(default="", max_length=500)


# --- OA Direct API v3.0 ---
OADirectChannelType = Literal["auto", "oa_cs", "oa_transaction", "oa_promotion"]
OADeliveryStrategy = Literal["oa_only", "oa_then_zns"]


class PatientOALinkCreate(BaseModel):
    zalo_user_id: str = Field(..., min_length=1, max_length=128)
    phone: str = Field(..., min_length=8, max_length=24)
    patient_code: str | None = Field(default=None, max_length=64)
    display_name: str | None = Field(default=None, max_length=128)
    is_follower: bool = True


class PatientOALinkOut(BaseModel):
    id: int
    zalo_user_id: str
    phone: str
    patient_code: str | None = None
    display_name: str = ""
    is_follower: bool = True
    within_48h_free: bool
    last_interaction_vn: str | None = None
    created_at_vn: str


class OADirectSendRequest(BaseModel):
    zalo_user_id: str | None = Field(default=None, max_length=128)
    phone: str | None = Field(default=None, max_length=24)
    patient_code: str | None = Field(default=None, max_length=64)
    channel_type: OADirectChannelType = "auto"
    delivery_strategy: OADeliveryStrategy = "oa_only"
    title: str | None = Field(default=None, max_length=255)
    message: str = Field(..., min_length=1, max_length=2000)
    idempotency_key: str | None = Field(default=None, max_length=128)


class OADirectSendResponse(BaseModel):
    id: int
    status: str
    channel_used: str
    delivery_strategy: str
    zalo_mode: str
    zalo_user_id: str | None = None
    phone: str | None = None
    recipient_name: str | None = None
    message_id: str | None = None
    cost_vnd: int
    duplicate_skipped: bool = False
    error_code: str | None = None
    error_message: str | None = None
    created_at_vn: str


class OAMessageLogOut(BaseModel):
    id: int
    idempotency_key: str
    zalo_user_id: str | None = None
    phone: str | None = None
    patient_code: str | None = None
    recipient_name: str | None = None
    channel_type: str
    delivery_strategy: str
    title: str | None = None
    message: str
    status: str
    zalo_mode: str
    message_id: str | None = None
    cost_vnd: int
    error_code: str | None = None
    error_message: str | None = None
    created_by: str
    created_at_vn: str


# --- Follower Sync & HIS Auto-Mapping (3-Tier) ---
class HISPatientIn(BaseModel):
    patient_code: str = Field(..., min_length=1, max_length=64)
    full_name: str = Field(..., min_length=1, max_length=128)
    phone: str = Field(..., min_length=8, max_length=24)
    department: str = Field(default="", max_length=128)
    last_visit_at: str | None = Field(default=None, max_length=64)


class HISPatientSyncRequest(BaseModel):
    patients: list[HISPatientIn] = Field(..., min_length=1)


class HISPatientOut(BaseModel):
    id: int
    patient_code: str
    full_name: str
    phone: str
    department: str = ""
    last_visit_vn: str | None = None
    updated_at_vn: str


class FollowerCandidateOut(BaseModel):
    id: int
    zalo_user_id: str
    display_name: str
    shared_phone: str | None = None
    oa_notes: str = ""
    match_status: str
    matched_patient_code: str | None = None
    matched_patient_name: str | None = None
    matched_patient_phone: str | None = None
    match_score: int = 0
    match_reason: str = ""
    info_requested_vn: str | None = None
    synced_at_vn: str


class CandidateConfirmRequest(BaseModel):
    patient_code: str | None = Field(default=None, max_length=64)
    phone: str | None = Field(default=None, max_length=24)


class FollowerSyncResponse(BaseModel):
    zalo_mode: str
    total_followers: int
    auto_mapped_phone: int
    suggested_name: int
    unmatched: int
    error_code: str | None = None
    error_message: str | None = None
    synced_at_vn: str


class MappingSummaryOut(BaseModel):
    total_his_patients: int
    total_followers: int
    auto_mapped_phone: int
    confirmed: int
    suggested_name: int
    unmatched: int


class QRFollowConfigUpdate(BaseModel):
    auto_request_info_on_follow: bool = True
    follow_request_title: str = Field(default="", max_length=160)
    follow_request_subtitle: str = Field(default="", max_length=320)
    qr_standee_headline: str = Field(default="", max_length=160)
    qr_standee_subtext: str = Field(default="", max_length=320)


class QRFollowSimulateRequest(BaseModel):
    zalo_user_id: str = Field(default="", max_length=128)
    sender_name: str = Field(default="Khách hàng quét QR", max_length=128)
    simulate_phone: str | None = Field(default=None, max_length=24)
