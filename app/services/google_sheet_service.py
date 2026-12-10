"""Optional non-blocking sync of Zalo OA follow & shared-phone events to Google Sheets via Apps Script."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import settings
from app.time_utils import format_vn_datetime, now_vn_naive


def push_event_to_google_sheet(
    *,
    event_type: str,
    zalo_user_id: str,
    display_name: str = "",
    phone: str = "",
    patient_code: str = "",
    match_status: str = "",
    note: str = "",
) -> dict[str, Any]:
    """POST a follow or user_submit_info record to a Google Apps Script Web App URL.

    Never raises so the Zalo OA webhook always returns HTTP 200 promptly.
    """
    webhook_url = (settings.google_sheet_webhook_url or "").strip()
    if not webhook_url:
        return {"ok": False, "skipped": True, "reason": "GOOGLE_SHEET_WEBHOOK_URL chưa cấu hình"}

    payload: dict[str, Any] = {
        "timestamp_vn": format_vn_datetime(now_vn_naive()),
        "event_type": event_type,
        "display_name": (display_name or "").strip(),
        "phone": (phone or "").strip(),
        "zalo_user_id": (zalo_user_id or "").strip(),
        "patient_code": (patient_code or "").strip(),
        "match_status": (match_status or "").strip(),
        "facility_name": settings.zalo_facility_name,
        "oa_id": settings.zalo_oa_id,
        "note": (note or "").strip(),
    }
    secret = (settings.google_sheet_webhook_secret or "").strip()
    if secret:
        payload["secret"] = secret

    try:
        with httpx.Client(timeout=5.0, follow_redirects=True) as client:
            resp = client.post(
                webhook_url,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
            if 200 <= resp.status_code < 300:
                return {"ok": True, "skipped": False, "status_code": resp.status_code}
            return {
                "ok": False,
                "skipped": False,
                "status_code": resp.status_code,
                "error_message": f"Google Sheet Web App trả HTTP {resp.status_code}",
            }
    except Exception as exc:
        return {
            "ok": False,
            "skipped": False,
            "error_message": f"Không thể đồng bộ Google Sheet: {exc}",
        }
