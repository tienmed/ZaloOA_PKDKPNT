"""Zalo OA & ZNS HTTP client with explicit sandbox mode and production pre-flight checks."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from typing import Any

import httpx

from app.config import settings
from app.time_utils import now_vn_naive

ZALO_OAUTH_TOKEN_URL = "https://oauth.zaloapp.com/v4/oa/access_token"
ZALO_ZNS_SEND_URL = "https://business.openapi.zalo.me/message/template"
ZALO_OA_CS_SEND_URL = "https://openapi.zalo.me/v3.0/oa/message/cs"
ZALO_OA_TRANSACTION_SEND_URL = "https://openapi.zalo.me/v3.0/oa/message/transaction"
ZALO_OA_PROMOTION_SEND_URL = "https://openapi.zalo.me/v3.0/oa/message/promotion"
ZALO_OA_USER_GETLIST_URL = "https://openapi.zalo.me/v3.0/oa/user/getlist"
ZALO_OA_USER_DETAIL_URL = "https://openapi.zalo.me/v3.0/oa/user/detail"


def check_oa_direct_preflight() -> dict[str, Any]:
    """Verify mandatory environment variables required for Zalo OA Direct API v3.0 (no ZNS templates required)."""
    required_map = {
        "ZALO_APP_ID": settings.zalo_app_id,
        "ZALO_APP_SECRET": settings.zalo_app_secret,
        "ZALO_WEBHOOK_SECRET": settings.zalo_webhook_secret,
    }
    missing = [key for key, value in required_map.items() if not value or value.strip() == ""]
    return {
        "ready_for_oa_direct": len(missing) == 0,
        "ready_for_production": len(missing) == 0,
        "missing_env": missing,
    }


def check_production_preflight() -> dict[str, Any]:
    """Verify all mandatory environment variables required for production mode."""
    required_map = {
        "ZALO_APP_ID": settings.zalo_app_id,
        "ZALO_APP_SECRET": settings.zalo_app_secret,
        "ZALO_WEBHOOK_SECRET": settings.zalo_webhook_secret,
        "ZNS_TEMPLATE_APPOINTMENT": settings.zns_template_appointment,
        "ZNS_TEMPLATE_RESULT": settings.zns_template_result,
        "ZNS_TEMPLATE_RATING": settings.zns_template_rating,
    }
    missing = [key for key, value in required_map.items() if not value or value.strip() == ""]
    return {
        "ready_for_production": len(missing) == 0,
        "missing_env": missing,
    }


def mask_token(token: str) -> str:
    """Return a safely masked representation of an OAuth token."""
    if not token:
        return "(chưa cấu hình)"
    if len(token) <= 12:
        return token[:3] + "***"
    return f"{token[:8]}...{token[-4:]}"


def send_zns_via_zalo(
    phone: str,
    template_id: str,
    template_data: dict[str, Any],
    tracking_id: str,
    access_token: str = "",
) -> dict[str, Any]:
    """Send a ZNS template message in sandbox or production mode."""
    mode = settings.zalo_mode
    if mode == "sandbox":
        return {
            "ok": True,
            "zalo_mode": "sandbox",
            "message_id": f"sbx_zns_{uuid.uuid4().hex[:12]}",
            "error_code": None,
            "error_message": None,
        }

    # Production mode: strict pre-flight check (NO silent mock)
    preflight = check_production_preflight()
    if not preflight["ready_for_production"]:
        missing_str = ", ".join(preflight["missing_env"])
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "BLOCKED_MISSING_ENV",
            "error_message": f"BLOCKED_MISSING_ENV: Thiếu biến môi trường production ({missing_str})",
            "missing_env": preflight["missing_env"],
        }

    if not access_token:
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "BLOCKED_MISSING_TOKEN",
            "error_message": "Chưa có Zalo OA access_token hợp lệ. Vui lòng làm mới token OA.",
        }

    payload = {
        "phone": phone,
        "template_id": template_id,
        "template_data": template_data,
        "tracking_id": tracking_id,
    }
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                ZALO_ZNS_SEND_URL,
                headers={"access_token": access_token, "Content-Type": "application/json"},
                json=payload,
            )
            data = resp.json()
    except Exception as exc:
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "ZALO_HTTP_ERROR",
            "error_message": f"Lỗi kết nối Zalo ZNS API: {exc}",
        }

    if data.get("error") == 0:
        msg_id = (data.get("data") or {}).get("msg_id") or f"zns_{uuid.uuid4().hex[:10]}"
        return {
            "ok": True,
            "zalo_mode": "production",
            "message_id": str(msg_id),
            "error_code": None,
            "error_message": None,
        }

    return {
        "ok": False,
        "zalo_mode": "production",
        "message_id": None,
        "error_code": str(data.get("error", "ZALO_API_ERROR")),
        "error_message": str(data.get("message") or "Zalo ZNS API từ chối yêu cầu"),
    }


def send_oa_cs_message(
    zalo_user_id: str,
    text: str,
    access_token: str = "",
) -> dict[str, Any]:
    """Send a customer service reply message via Zalo OA CS API v3.0."""
    mode = settings.zalo_mode
    if mode == "sandbox":
        return {
            "ok": True,
            "zalo_mode": "sandbox",
            "message_id": f"sbx_cs_{uuid.uuid4().hex[:12]}",
            "error_code": None,
            "error_message": None,
        }

    preflight = check_oa_direct_preflight()
    if not preflight["ready_for_oa_direct"]:
        missing_str = ", ".join(preflight["missing_env"])
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "BLOCKED_MISSING_ENV",
            "error_message": f"BLOCKED_MISSING_ENV: Thiếu biến môi trường OA Direct production ({missing_str})",
            "missing_env": preflight["missing_env"],
        }

    if not access_token:
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "BLOCKED_MISSING_TOKEN",
            "error_message": "Chưa có Zalo OA access_token hợp lệ.",
        }

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                ZALO_OA_CS_SEND_URL,
                headers={"access_token": access_token, "Content-Type": "application/json"},
                json={"recipient": {"user_id": zalo_user_id}, "message": {"text": text}},
            )
            data = resp.json()
    except Exception as exc:
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "ZALO_HTTP_ERROR",
            "error_message": f"Lỗi kết nối Zalo OA CS API: {exc}",
        }

    if data.get("error") == 0:
        msg_id = (data.get("data") or {}).get("message_id") or f"cs_{uuid.uuid4().hex[:10]}"
        return {
            "ok": True,
            "zalo_mode": "production",
            "message_id": str(msg_id),
            "error_code": None,
            "error_message": None,
        }

    return {
        "ok": False,
        "zalo_mode": "production",
        "message_id": None,
        "error_code": str(data.get("error", "ZALO_API_ERROR")),
        "error_message": str(data.get("message") or "Zalo OA CS API từ chối yêu cầu"),
    }


def send_oa_transaction_message(
    zalo_user_id: str,
    title: str,
    content: str,
    extra_rows: list[dict[str, str]] | None = None,
    button_title: str | None = None,
    button_url: str | None = None,
    access_token: str = "",
) -> dict[str, Any]:
    """Send a Zalo OA Transaction message via API v3.0 (/v3.0/oa/message/transaction)."""
    mode = settings.zalo_mode
    if mode == "sandbox":
        return {
            "ok": True,
            "zalo_mode": "sandbox",
            "message_id": f"sbx_tx_{uuid.uuid4().hex[:12]}",
            "error_code": None,
            "error_message": None,
        }

    preflight = check_oa_direct_preflight()
    if not preflight["ready_for_oa_direct"]:
        missing_str = ", ".join(preflight["missing_env"])
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "BLOCKED_MISSING_ENV",
            "error_message": f"BLOCKED_MISSING_ENV: Thiếu biến môi trường OA Direct production ({missing_str})",
            "missing_env": preflight["missing_env"],
        }

    if not access_token:
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "BLOCKED_MISSING_TOKEN",
            "error_message": "Chưa có Zalo OA access_token hợp lệ.",
        }

    elements: list[dict[str, Any]] = [
        {"type": "header", "content": title or "Thông báo Y tế", "align": "left"},
        {"type": "text", "content": content, "align": "left"},
    ]
    if extra_rows:
        elements.append({"type": "table", "content": extra_rows})

    template_payload: dict[str, Any] = {
        "template_type": "transaction_order",
        "language": "VI",
        "elements": elements,
    }
    if button_title and button_url:
        template_payload["buttons"] = [
            {
                "title": button_title,
                "type": "oa.open.url",
                "payload": {"url": button_url},
            }
        ]

    payload = {
        "recipient": {"user_id": zalo_user_id},
        "message": {
            "attachment": {
                "type": "template",
                "payload": template_payload,
            }
        },
    }

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                ZALO_OA_TRANSACTION_SEND_URL,
                headers={"access_token": access_token, "Content-Type": "application/json"},
                json=payload,
            )
            data = resp.json()
    except Exception as exc:
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "ZALO_HTTP_ERROR",
            "error_message": f"Lỗi kết nối Zalo OA Transaction API: {exc}",
        }

    if data.get("error") == 0:
        msg_id = (data.get("data") or {}).get("message_id") or f"tx_{uuid.uuid4().hex[:10]}"
        return {
            "ok": True,
            "zalo_mode": "production",
            "message_id": str(msg_id),
            "error_code": None,
            "error_message": None,
        }

    return {
        "ok": False,
        "zalo_mode": "production",
        "message_id": None,
        "error_code": str(data.get("error", "ZALO_API_ERROR")),
        "error_message": str(data.get("message") or "Zalo OA Transaction API từ chối yêu cầu"),
    }


def send_oa_promotion_message(
    zalo_user_id: str,
    title: str,
    content: str,
    button_title: str | None = None,
    button_url: str | None = None,
    access_token: str = "",
) -> dict[str, Any]:
    """Send a Zalo OA Promotion message via API v3.0 (/v3.0/oa/message/promotion)."""
    mode = settings.zalo_mode
    if mode == "sandbox":
        return {
            "ok": True,
            "zalo_mode": "sandbox",
            "message_id": f"sbx_promo_{uuid.uuid4().hex[:12]}",
            "error_code": None,
            "error_message": None,
        }

    preflight = check_oa_direct_preflight()
    if not preflight["ready_for_oa_direct"]:
        missing_str = ", ".join(preflight["missing_env"])
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "BLOCKED_MISSING_ENV",
            "error_message": f"BLOCKED_MISSING_ENV: Thiếu biến môi trường OA Direct production ({missing_str})",
            "missing_env": preflight["missing_env"],
        }

    if not access_token:
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "BLOCKED_MISSING_TOKEN",
            "error_message": "Chưa có Zalo OA access_token hợp lệ.",
        }

    template_payload: dict[str, Any] = {
        "template_type": "promotion",
        "elements": [
            {"type": "header", "content": title or "Thông báo & Ưu đãi Y tế", "align": "left"},
            {"type": "text", "content": content, "align": "left"},
        ],
    }
    if button_title and button_url:
        template_payload["buttons"] = [
            {
                "title": button_title,
                "type": "oa.open.url",
                "payload": {"url": button_url},
            }
        ]

    payload = {
        "recipient": {"user_id": zalo_user_id},
        "message": {
            "attachment": {
                "type": "template",
                "payload": template_payload,
            }
        },
    }

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                ZALO_OA_PROMOTION_SEND_URL,
                headers={"access_token": access_token, "Content-Type": "application/json"},
                json=payload,
            )
            data = resp.json()
    except Exception as exc:
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "ZALO_HTTP_ERROR",
            "error_message": f"Lỗi kết nối Zalo OA Promotion API: {exc}",
        }

    if data.get("error") == 0:
        msg_id = (data.get("data") or {}).get("message_id") or f"promo_{uuid.uuid4().hex[:10]}"
        return {
            "ok": True,
            "zalo_mode": "production",
            "message_id": str(msg_id),
            "error_code": None,
            "error_message": None,
        }

    return {
        "ok": False,
        "zalo_mode": "production",
        "message_id": None,
        "error_code": str(data.get("error", "ZALO_API_ERROR")),
        "error_message": str(data.get("message") or "Zalo OA Promotion API từ chối yêu cầu"),
    }


def refresh_oa_oauth_token(current_refresh_token: str) -> dict[str, Any]:
    """Refresh Zalo OA OAuth v4 access_token and refresh_token."""
    mode = settings.zalo_mode
    now = now_vn_naive()

    if mode == "sandbox":
        return {
            "ok": True,
            "zalo_mode": "sandbox",
            "access_token": f"sbx_at_{uuid.uuid4().hex}",
            "refresh_token": f"sbx_rt_{uuid.uuid4().hex}",
            "expires_at": now + timedelta(hours=25),
            "last_refreshed_at": now,
            "status": "sandbox_active",
            "error_code": None,
            "error_message": None,
        }

    missing: list[str] = []
    if not settings.zalo_app_id:
        missing.append("ZALO_APP_ID")
    if not settings.zalo_app_secret:
        missing.append("ZALO_APP_SECRET")
    effective_rt = current_refresh_token or settings.zalo_initial_refresh_token
    if not effective_rt:
        missing.append("ZALO_INITIAL_REFRESH_TOKEN")

    if missing:
        return {
            "ok": False,
            "zalo_mode": "production",
            "error_code": "BLOCKED_MISSING_ENV",
            "error_message": f"BLOCKED_MISSING_ENV: Thiếu cấu hình OAuth production ({', '.join(missing)})",
            "missing_env": missing,
        }

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                ZALO_OAUTH_TOKEN_URL,
                headers={
                    "secret_key": settings.zalo_app_secret,
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={
                    "refresh_token": effective_rt,
                    "app_id": settings.zalo_app_id,
                    "grant_type": "refresh_token",
                },
            )
            data = resp.json()
    except Exception as exc:
        return {
            "ok": False,
            "zalo_mode": "production",
            "error_code": "ZALO_OAUTH_HTTP_ERROR",
            "error_message": f"Lỗi gọi Zalo OAuth v4: {exc}",
        }

    if data.get("access_token"):
        expires_in = int(data.get("expires_in", 90000))
        return {
            "ok": True,
            "zalo_mode": "production",
            "access_token": str(data["access_token"]),
            "refresh_token": str(data.get("refresh_token") or effective_rt),
            "expires_at": now + timedelta(seconds=expires_in),
            "last_refreshed_at": now,
            "status": "active",
            "error_code": None,
            "error_message": None,
        }

    return {
        "ok": False,
        "zalo_mode": "production",
        "error_code": str(data.get("error", "ZALO_OAUTH_ERROR")),
        "error_message": str(data.get("error_description") or data.get("message") or "Không thể làm mới OA token"),
    }


def fetch_oa_followers(
    offset: int = 0,
    count: int = 50,
    access_token: str = "",
) -> dict[str, Any]:
    """Fetch Zalo OA followers list & details (sandbox returns 5 sample followers covering all 3 tiers)."""
    mode = settings.zalo_mode
    if mode == "sandbox":
        sandbox_followers = [
            {
                "zalo_user_id": "zalo_flw_001",
                "display_name": "Lê Minh Cường",
                "avatar_url": None,
                "shared_phone": "0909111222",
                "oa_notes": "Follower đã chia sẻ SĐT",
            },
            {
                "zalo_user_id": "zalo_flw_002",
                "display_name": "Phạm Thị Dung",
                "avatar_url": None,
                "shared_phone": "0918222333",
                "oa_notes": "Follower đã chia sẻ SĐT",
            },
            {
                "zalo_user_id": "zalo_flw_003",
                "display_name": "Hoang Van Em",
                "avatar_url": None,
                "shared_phone": None,
                "oa_notes": "Follower cũ chưa chia sẻ SĐT",
            },
            {
                "zalo_user_id": "zalo_flw_004",
                "display_name": "Nguyễn Thị Phương",
                "avatar_url": None,
                "shared_phone": None,
                "oa_notes": "Follower cũ chưa chia sẻ SĐT",
            },
            {
                "zalo_user_id": "zalo_flw_005",
                "display_name": "Khách Vãng Lai Zalo",
                "avatar_url": None,
                "shared_phone": None,
                "oa_notes": "Chưa có trong HIS",
            },
        ]
        safe_offset = max(0, int(offset))
        safe_count = max(1, int(count))
        sliced = sandbox_followers[safe_offset : safe_offset + safe_count]
        return {
            "ok": True,
            "zalo_mode": "sandbox",
            "total": len(sandbox_followers),
            "followers": sliced,
            "error_code": None,
            "error_message": None,
        }

    preflight = check_oa_direct_preflight()
    if not preflight["ready_for_oa_direct"]:
        missing_str = ", ".join(preflight["missing_env"])
        return {
            "ok": False,
            "zalo_mode": "production",
            "error_code": "BLOCKED_MISSING_ENV",
            "error_message": f"BLOCKED_MISSING_ENV: Thiếu biến môi trường OA Direct production ({missing_str})",
            "missing_env": preflight["missing_env"],
            "followers": [],
        }

    if not access_token:
        return {
            "ok": False,
            "zalo_mode": "production",
            "error_code": "BLOCKED_MISSING_TOKEN",
            "error_message": "Chưa có Zalo OA access_token hợp lệ.",
            "followers": [],
        }

    headers = {"access_token": access_token}
    try:
        with httpx.Client(timeout=15.0) as client:
            list_resp = client.get(
                ZALO_OA_USER_GETLIST_URL,
                headers=headers,
                params={"data": json.dumps({"offset": max(0, int(offset)), "count": max(1, min(50, int(count)))})},
            )
            list_data = list_resp.json()
            if list_data.get("error") != 0:
                return {
                    "ok": False,
                    "zalo_mode": "production",
                    "error_code": str(list_data.get("error", "ZALO_API_ERROR")),
                    "error_message": str(list_data.get("message") or "Không thể lấy danh sách Follower Zalo OA"),
                    "followers": [],
                }

            payload_data = list_data.get("data") or {}
            raw_users = payload_data.get("users") or []
            total = int(payload_data.get("total") or len(raw_users))
            followers: list[dict[str, Any]] = []

            for item in raw_users:
                uid = str(item.get("user_id") or "").strip() if isinstance(item, dict) else str(item or "").strip()
                if not uid:
                    continue
                display_name = ""
                avatar_url: str | None = None
                shared_phone: str | None = None
                oa_notes = ""

                try:
                    detail_resp = client.get(
                        ZALO_OA_USER_DETAIL_URL,
                        headers=headers,
                        params={"data": json.dumps({"user_id": uid})},
                    )
                    detail_json = detail_resp.json()
                    if detail_json.get("error") == 0:
                        uinfo = detail_json.get("data") or {}
                        display_name = str(uinfo.get("display_name") or "").strip()
                        avatar_url = uinfo.get("avatar") or (uinfo.get("avatars") or {}).get("240")
                        shared_info = uinfo.get("shared_info") or {}
                        raw_shared_phone = shared_info.get("phone")
                        if raw_shared_phone:
                            shared_phone = str(raw_shared_phone).strip()
                        notes_info = uinfo.get("notes_info")
                        if isinstance(notes_info, list):
                            oa_notes = "; ".join(str(n).strip() for n in notes_info if str(n).strip())
                        elif notes_info:
                            oa_notes = str(notes_info).strip()
                except Exception:
                    pass

                followers.append(
                    {
                        "zalo_user_id": uid,
                        "display_name": display_name or f"Zalo User {uid[-4:]}",
                        "avatar_url": avatar_url,
                        "shared_phone": shared_phone,
                        "oa_notes": oa_notes,
                    }
                )

            return {
                "ok": True,
                "zalo_mode": "production",
                "total": total,
                "followers": followers,
                "error_code": None,
                "error_message": None,
            }
    except Exception as exc:
        return {
            "ok": False,
            "zalo_mode": "production",
            "error_code": "ZALO_HTTP_ERROR",
            "error_message": f"Lỗi kết nối Zalo OA Follower API: {exc}",
            "followers": [],
        }


def send_request_user_info(
    zalo_user_id: str,
    title: str | None = None,
    subtitle: str | None = None,
    access_token: str = "",
) -> dict[str, Any]:
    """Send a Zalo OA request_user_info template card to prompt the follower to share their phone."""
    mode = settings.zalo_mode
    if mode == "sandbox":
        return {
            "ok": True,
            "zalo_mode": "sandbox",
            "message_id": f"sbx_reqinfo_{uuid.uuid4().hex[:12]}",
            "error_code": None,
            "error_message": None,
        }

    preflight = check_oa_direct_preflight()
    if not preflight["ready_for_oa_direct"]:
        missing_str = ", ".join(preflight["missing_env"])
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "BLOCKED_MISSING_ENV",
            "error_message": f"BLOCKED_MISSING_ENV: Thiếu biến môi trường OA Direct production ({missing_str})",
            "missing_env": preflight["missing_env"],
        }

    if not access_token:
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "BLOCKED_MISSING_TOKEN",
            "error_message": "Chưa có Zalo OA access_token hợp lệ.",
        }

    effective_title = (title or "").strip() or f"Liên kết hồ sơ bệnh nhân — {settings.zalo_facility_name}"
    effective_subtitle = (subtitle or "").strip() or (
        "Chia sẻ Số điện thoại để nhận lịch hẹn khám & kết quả xét nghiệm miễn phí qua Zalo OA."
    )
    payload = {
        "recipient": {"user_id": zalo_user_id},
        "message": {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "request_user_info",
                    "elements": [
                        {
                            "title": effective_title,
                            "subtitle": effective_subtitle,
                            "image_url": "",
                        }
                    ],
                },
            }
        },
    }

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                ZALO_OA_CS_SEND_URL,
                headers={"access_token": access_token, "Content-Type": "application/json"},
                json=payload,
            )
            data = resp.json()
    except Exception as exc:
        return {
            "ok": False,
            "zalo_mode": "production",
            "message_id": None,
            "error_code": "ZALO_HTTP_ERROR",
            "error_message": f"Lỗi kết nối Zalo OA Request Info API: {exc}",
        }

    if data.get("error") == 0:
        msg_id = (data.get("data") or {}).get("message_id") or f"reqinfo_{uuid.uuid4().hex[:10]}"
        return {
            "ok": True,
            "zalo_mode": "production",
            "message_id": str(msg_id),
            "error_code": None,
            "error_message": None,
        }

    return {
        "ok": False,
        "zalo_mode": "production",
        "message_id": None,
        "error_code": str(data.get("error", "ZALO_API_ERROR")),
        "error_message": str(data.get("message") or "Zalo OA Request User Info API từ chối yêu cầu"),
    }
