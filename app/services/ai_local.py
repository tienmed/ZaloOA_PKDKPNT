"""STRICT TIER-1 AI LOCAL service (0đ cost, zero Cloud AI calls, mandatory Static Medical Fallback)."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import settings

SYSTEM_MEDICAL_PROMPT = (
    "Bạn là trợ lý CSKH của {facility_name}. "
    "Hãy trả lời ngắn gọn, lịch sự, chính xác bằng tiếng Việt về lịch khám, thủ tục BHYT, "
    "chuẩn bị xét nghiệm, tra cứu kết quả. Không tự ý chẩn đoán hay kê đơn thuốc. "
    "Nếu câu hỏi vượt quá phạm vi hướng dẫn cơ bản hoặc có dấu hiệu cấp cứu, hãy mời bệnh nhân "
    "gọi hotline {hotline} hoặc gõ 'gặp nhân viên' để kết nối CSKH."
)


def static_medical_fallback_reply() -> str:
    """Deterministic 0đ static medical template used whenever Tier-1 Local AI is disabled or unreachable."""
    return (
        f"Cảm ơn Quý khách đã nhắn tin cho {settings.zalo_facility_name}. "
        f"Hiện tại hệ thống trợ lý tự động chưa thể phân tích chi tiết câu hỏi này. "
        f"Để được nhân viên y tế / CSKH hỗ trợ chính xác nhất, Quý khách vui lòng:\n"
        f"- Gõ \"gặp nhân viên\" để chuyển trực tiếp tới bộ phận CSKH\n"
        f"- Hoặc gọi Hotline {settings.zalo_hotline} (hỗ trợ đặt lịch, kết quả & cấp cứu)."
    )


def _call_qwen_local(user_text: str, system_prompt: str, timeout: float) -> str | None:
    if not settings.ai_local_qwen_url:
        return None
    payload = {
        "model": settings.ai_local_qwen_model or "qwen",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text},
        ],
        "temperature": 0.2,
        "max_tokens": 350,
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(settings.ai_local_qwen_url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            choices = data.get("choices") or []
            if choices:
                content = ((choices[0].get("message") or {}).get("content") or "").strip()
                return content or None
    except Exception:
        return None
    return None


def _call_gemma_local(user_text: str, system_prompt: str, timeout: float) -> str | None:
    """Fallback Tầng 1 Local (mặc định Qwen2.5-7B OpenAI-compatible; giữ tương thích ngược custom endpoint)."""
    if not settings.ai_local_gemma_url:
        return None
    is_openai = settings.ai_local_gemma_url.rstrip("/").endswith("/chat/completions")
    payload = (
        {
            "model": "qwen2.5-7b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text},
            ],
            "temperature": 0.3,
            "max_tokens": 512,
        }
        if is_openai
        else {
            "prompt": f"{system_prompt}\n\nCâu hỏi của bệnh nhân: {user_text}",
            "message": user_text,
        }
    )
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(settings.ai_local_gemma_url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            choices = data.get("choices")
            if isinstance(choices, list) and choices:
                content = ((choices[0].get("message") or {}).get("content") or "").strip()
                if content:
                    return content
            for key in ("reply", "response", "text", "content", "answer"):
                val = data.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
    except Exception:
        return None
    return None


def _call_ollama_local(user_text: str, system_prompt: str, timeout: float) -> str | None:
    if not settings.ai_local_ollama_url:
        return None
    payload = {
        "model": settings.ai_local_ollama_model or "qwen2.5:7b",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text},
        ],
        "stream": False,
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(settings.ai_local_ollama_url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            content = ((data.get("message") or {}).get("content") or "").strip()
            return content or None
    except Exception:
        return None
    return None


def generate_local_medical_reply(user_text: str, faq_context: str = "") -> dict[str, Any]:
    """
    Generate a medical CSKH reply strictly using Tier-1 Local AI (0đ).
    Chain: Qwen Local -> Gemma 4 Local -> Ollama Local -> Static Medical Fallback.
    """
    if not settings.ai_local_enabled:
        return {
            "reply_text": static_medical_fallback_reply(),
            "source": "static_medical_fallback",
            "cost_vnd": 0,
        }

    system_prompt = SYSTEM_MEDICAL_PROMPT.format(
        facility_name=settings.zalo_facility_name,
        hotline=settings.zalo_hotline,
    )
    if faq_context:
        system_prompt += f"\n\nThông tin tham khảo nội viện:\n{faq_context}"

    timeout = max(0.5, float(settings.ai_local_timeout_sec))

    providers = [
        ("ai_local_qwen", _call_qwen_local),
        ("ai_local_gemma", _call_gemma_local),
        ("ai_local_ollama", _call_ollama_local),
    ]
    for source_name, caller in providers:
        reply = caller(user_text, system_prompt, timeout)
        if reply:
            return {
                "reply_text": reply,
                "source": source_name,
                "cost_vnd": 0,
            }

    return {
        "reply_text": static_medical_fallback_reply(),
        "source": "static_medical_fallback",
        "cost_vnd": 0,
    }


def _probe_endpoint(name: str, url: str, timeout: float = 1.5) -> dict[str, Any]:
    if not url:
        return {"name": name, "url": "", "status": "unconfigured", "reachable": False}
    try:
        base_url = url.split("/chat")[0].split("/api/")[0]
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(base_url)
            reachable = resp.status_code < 500
            return {
                "name": name,
                "url": url,
                "status": "online" if reachable else "degraded",
                "http_status": resp.status_code,
                "reachable": reachable,
            }
    except Exception as exc:
        return {
            "name": name,
            "url": url,
            "status": "offline",
            "reachable": False,
            "error": type(exc).__name__,
        }


def check_ai_local_health() -> dict[str, Any]:
    """Inspect Tier-1 Local AI endpoints quickly without ever calling Cloud AI."""
    probe_timeout = min(1.5, max(0.5, float(settings.ai_local_timeout_sec)))
    providers = [
        _probe_endpoint("qwen_local", settings.ai_local_qwen_url, probe_timeout),
        _probe_endpoint("gemma4_local", settings.ai_local_gemma_url, probe_timeout),
        _probe_endpoint("ollama_local", settings.ai_local_ollama_url, probe_timeout),
    ]
    active_provider = None
    if settings.ai_local_enabled:
        for item in providers:
            if item["reachable"]:
                active_provider = item["name"]
                break

    return {
        "enabled": settings.ai_local_enabled,
        "active_provider": active_provider or "static_medical_fallback",
        "providers": providers,
        "fallback_mode": "static_medical_template",
        "cost_vnd": 0,
    }
