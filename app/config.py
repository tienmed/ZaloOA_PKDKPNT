"""Application configuration with automatic .env.local loading and dynamic paths."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR: Path = Path(__file__).resolve().parent.parent
ENV_LOCAL_PATH: Path = BASE_DIR / ".env.local"
DATA_DIR: Path = BASE_DIR / "data"
STATIC_DIR: Path = BASE_DIR / "app" / "static"


def _parse_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE pairs from a local .env file without external dependencies."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def _get_env(env_file: dict[str, str], key: str, default: str = "") -> str:
    """System environment variables take precedence over .env.local."""
    if key in os.environ:
        return os.environ[key]
    return env_file.get(key, default)


def _get_int(env_file: dict[str, str], key: str, default: int) -> int:
    raw = _get_env(env_file, key, str(default)).strip()
    try:
        return int(raw)
    except ValueError:
        return default


def _get_float(env_file: dict[str, str], key: str, default: float) -> float:
    raw = _get_env(env_file, key, str(default)).strip()
    try:
        return float(raw)
    except ValueError:
        return default


def _get_bool(env_file: dict[str, str], key: str, default: bool) -> bool:
    raw = _get_env(env_file, key, "true" if default else "false").strip().lower()
    return raw in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    """Strongly typed runtime settings."""

    zalo_mode: str
    zalo_oa_id: str
    zalo_oa_name: str
    zalo_facility_name: str
    zalo_hotline: str
    zalo_portal_url: str
    zalo_auto_request_info_on_follow: bool
    zalo_follow_request_title: str
    zalo_follow_request_subtitle: str

    zalo_app_id: str
    zalo_app_secret: str
    zalo_webhook_secret: str
    zalo_initial_refresh_token: str

    zns_template_appointment: str
    zns_template_result: str
    zns_template_rating: str

    zns_cost_transaction_vnd: int
    zns_cost_rating_vnd: int
    zns_monthly_budget_vnd: int

    his_api_key: str
    app_secret_key: str
    default_admin_username: str
    default_admin_password: str
    default_cskh_username: str
    default_cskh_password: str

    database_url: str
    google_sheet_webhook_url: str
    google_sheet_webhook_secret: str

    ai_local_enabled: bool
    ai_local_qwen_url: str
    ai_local_qwen_model: str
    ai_local_gemma_url: str
    ai_local_ollama_url: str
    ai_local_ollama_model: str
    ai_local_timeout_sec: float

    @classmethod
    def load(cls, env_path: Path | None = None) -> "Settings":
        file_values = _parse_env_file(env_path or ENV_LOCAL_PATH)

        raw_db_url = _get_env(file_values, "DATABASE_URL", "").strip()
        if raw_db_url.startswith("postgres://"):
            raw_db_url = "postgresql+psycopg2://" + raw_db_url[len("postgres://") :]
        elif raw_db_url.startswith("postgresql://"):
            raw_db_url = "postgresql+psycopg2://" + raw_db_url[len("postgresql://") :]
        elif not raw_db_url:
            if os.environ.get("VERCEL"):
                raw_db_url = "sqlite:////tmp/gateway.db"
            else:
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                raw_db_url = f"sqlite:///{(DATA_DIR / 'gateway.db').as_posix()}"

        mode = _get_env(file_values, "ZALO_MODE", "sandbox").strip().lower()
        if mode not in {"sandbox", "production"}:
            mode = "sandbox"

        return cls(
            zalo_mode=mode,
            zalo_oa_id=_get_env(file_values, "ZALO_OA_ID", "251005438065116569").strip(),
            zalo_oa_name=_get_env(file_values, "ZALO_OA_NAME", "Zalo OA Y Tế & Dược Phẩm").strip(),
            zalo_facility_name=_get_env(file_values, "ZALO_FACILITY_NAME", "Cơ sở Y tế & Dược phẩm").strip(),
            zalo_hotline=_get_env(file_values, "ZALO_HOTLINE", "19001234").strip(),
            zalo_portal_url=_get_env(file_values, "ZALO_PORTAL_URL", "https://tra-cuu.noivien.local").strip(),
            zalo_auto_request_info_on_follow=_get_bool(file_values, "ZALO_AUTO_REQUEST_INFO_ON_FOLLOW", True),
            zalo_follow_request_title=_get_env(
                file_values,
                "ZALO_FOLLOW_REQUEST_TITLE",
                "Chia sẻ SĐT nhận lịch khám & kết quả miễn phí",
            ).strip(),
            zalo_follow_request_subtitle=_get_env(
                file_values,
                "ZALO_FOLLOW_REQUEST_SUBTITLE",
                "Bấm Chia sẻ để dùng ngay SĐT Zalo mặc định của Quý khách, không cần nhập tay.",
            ).strip(),
            zalo_app_id=_get_env(file_values, "ZALO_APP_ID", "").strip(),
            zalo_app_secret=_get_env(file_values, "ZALO_APP_SECRET", "").strip(),
            zalo_webhook_secret=_get_env(file_values, "ZALO_WEBHOOK_SECRET", "").strip(),
            zalo_initial_refresh_token=_get_env(file_values, "ZALO_INITIAL_REFRESH_TOKEN", "").strip(),
            zns_template_appointment=_get_env(file_values, "ZNS_TEMPLATE_APPOINTMENT", "").strip(),
            zns_template_result=_get_env(file_values, "ZNS_TEMPLATE_RESULT", "").strip(),
            zns_template_rating=_get_env(file_values, "ZNS_TEMPLATE_RATING", "").strip(),
            zns_cost_transaction_vnd=_get_int(file_values, "ZNS_COST_TRANSACTION_VND", 250),
            zns_cost_rating_vnd=_get_int(file_values, "ZNS_COST_RATING_VND", 220),
            zns_monthly_budget_vnd=_get_int(file_values, "ZNS_MONTHLY_BUDGET_VND", 1_000_000),
            his_api_key=_get_env(file_values, "HIS_API_KEY", "his-local-dev-key-2026").strip(),
            app_secret_key=_get_env(
                file_values,
                "APP_SECRET_KEY",
                "zalo-oa-gateway-local-dev-secret-2026-change-in-prod",
            ).strip(),
            default_admin_username=_get_env(file_values, "DEFAULT_ADMIN_USERNAME", "admin").strip(),
            default_admin_password=_get_env(file_values, "DEFAULT_ADMIN_PASSWORD", "Admin@2026").strip(),
            default_cskh_username=_get_env(file_values, "DEFAULT_CSKH_USERNAME", "cskh").strip(),
            default_cskh_password=_get_env(file_values, "DEFAULT_CSKH_PASSWORD", "Cskh@2026").strip(),
            database_url=raw_db_url,
            google_sheet_webhook_url=_get_env(file_values, "GOOGLE_SHEET_WEBHOOK_URL", "").strip(),
            google_sheet_webhook_secret=_get_env(file_values, "GOOGLE_SHEET_WEBHOOK_SECRET", "").strip(),
            ai_local_enabled=_get_bool(file_values, "AI_LOCAL_ENABLED", True),
            ai_local_qwen_url=_get_env(
                file_values,
                "AI_LOCAL_QWEN_URL",
                "https://pnt.badt.vn/qwen4/v1/chat/completions",
            ).strip(),
            ai_local_qwen_model=_get_env(file_values, "AI_LOCAL_QWEN_MODEL", "qwen4-35b-a3b").strip(),
            ai_local_gemma_url=_get_env(
                file_values,
                "AI_LOCAL_GEMMA_URL",
                "https://pnt.badt.vn/qwen/v1/chat/completions",
            ).strip(),
            ai_local_ollama_url=_get_env(
                file_values,
                "AI_LOCAL_OLLAMA_URL",
                "http://127.0.0.1:11434/api/chat",
            ).strip(),
            ai_local_ollama_model=_get_env(file_values, "AI_LOCAL_OLLAMA_MODEL", "qwen2.5:7b").strip(),
            ai_local_timeout_sec=_get_float(file_values, "AI_LOCAL_TIMEOUT_SEC", 15.0),
        )


settings: Settings = Settings.load()


def reload_settings() -> Settings:
    """Reload settings from environment and .env.local (useful in tests)."""
    global settings
    settings = Settings.load()
    return settings
