"""ZNS sending service with idempotency, 100% VNĐ budget control, and Excel/CSV batch import."""

from __future__ import annotations

import csv
import io
import json
import re
import uuid
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import OATokenState, ZNSLog
from app.services.zalo_client import send_zns_via_zalo
from app.time_utils import (
    day_start_vn_naive,
    days_remaining_in_month_vn,
    format_vn_datetime,
    month_start_vn_naive,
    now_vn_naive,
)

TEMPLATE_COLUMNS: dict[str, list[str]] = {
    "appointment": ["phone", "patient_name", "appointment_time", "department", "doctor_name", "idempotency_key"],
    "result": ["phone", "patient_name", "result_code", "visit_date", "portal_url", "idempotency_key"],
    "rating": ["phone", "patient_name", "visit_date", "department", "idempotency_key"],
}

COLUMN_ALIASES: dict[str, str] = {
    "sdt": "phone",
    "so_dien_thoai": "phone",
    "dien_thoai": "phone",
    "ho_ten": "patient_name",
    "ten_benh_nhan": "patient_name",
    "gio_kham": "appointment_time",
    "ngay_gio_kham": "appointment_time",
    "khoa_phong": "department",
    "chuyen_khoa": "department",
    "bac_si": "doctor_name",
    "ma_ho_so": "result_code",
    "ma_ket_qua": "result_code",
    "ngay_kham": "visit_date",
    "link_tra_cuu": "portal_url",
    "ma_giao_dich": "idempotency_key",
}


def normalize_vn_phone(raw_phone: str) -> str:
    """Normalize Vietnamese phone number to 84xxxxxxxxx format."""
    cleaned = re.sub(r"[\s\-\.\(\)\+]+", "", str(raw_phone or "").strip())
    if not cleaned:
        raise ValueError("Số điện thoại không được để trống")
    if cleaned.startswith("0"):
        cleaned = "84" + cleaned[1:]
    if not re.fullmatch(r"84\d{8,10}", cleaned):
        raise ValueError(f"Số điện thoại Việt Nam không hợp lệ: {raw_phone}")
    return cleaned


def get_template_id(template_type: str) -> str:
    mapping = {
        "appointment": settings.zns_template_appointment,
        "result": settings.zns_template_result,
        "rating": settings.zns_template_rating,
    }
    return mapping.get(template_type, "")


def get_template_cost_vnd(template_type: str) -> int:
    if template_type == "rating":
        return int(settings.zns_cost_rating_vnd)
    return int(settings.zns_cost_transaction_vnd)


def get_budget_summary(db: Session) -> dict[str, Any]:
    """Compute monthly and daily ZNS budget strictly in integer VNĐ."""
    month_start = month_start_vn_naive()
    day_start = day_start_vn_naive()

    spent_month = db.scalar(
        select(func.coalesce(func.sum(ZNSLog.cost_vnd), 0)).where(
            ZNSLog.status == "sent",
            ZNSLog.created_at >= month_start,
        )
    ) or 0
    spent_today = db.scalar(
        select(func.coalesce(func.sum(ZNSLog.cost_vnd), 0)).where(
            ZNSLog.status == "sent",
            ZNSLog.created_at >= day_start,
        )
    ) or 0

    monthly_budget = int(settings.zns_monthly_budget_vnd)
    spent_month_int = int(spent_month)
    spent_today_int = int(spent_today)
    remaining_month = max(0, monthly_budget - spent_month_int)
    days_left = days_remaining_in_month_vn()
    daily_limit = remaining_month // days_left if days_left > 0 else remaining_month
    percent_used = round((spent_month_int / monthly_budget) * 100, 2) if monthly_budget > 0 else 0.0

    return {
        "monthly_budget_vnd": monthly_budget,
        "spent_month_vnd": spent_month_int,
        "remaining_month_vnd": remaining_month,
        "spent_today_vnd": spent_today_int,
        "daily_limit_vnd": int(daily_limit),
        "percent_used": percent_used,
    }


def _get_current_oa_access_token(db: Session) -> str:
    token_state = db.scalar(select(OATokenState).where(OATokenState.oa_id == settings.zalo_oa_id))
    return token_state.access_token if token_state else ""


def send_zns_message(
    db: Session,
    phone: str,
    template_type: str,
    template_data: dict[str, Any],
    idempotency_key: str | None = None,
    created_by: str = "system",
) -> dict[str, Any]:
    """Send a single ZNS message with idempotency protection and monthly VNĐ budget enforcement."""
    normalized_phone = normalize_vn_phone(phone)
    idem_key = (idempotency_key or "").strip() or f"zns_{uuid.uuid4().hex[:16]}"
    template_id = get_template_id(template_type)
    unit_cost = get_template_cost_vnd(template_type)

    # 1. Idempotency check
    existing = db.scalar(select(ZNSLog).where(ZNSLog.idempotency_key == idem_key))
    if existing is not None:
        return {
            "id": existing.id,
            "status": existing.status,
            "zalo_mode": existing.zalo_mode,
            "message_id": existing.message_id,
            "cost_vnd": 0,
            "duplicate_skipped": True,
            "error_code": existing.error_code,
            "error_message": "Bỏ qua do trùng lặp idempotency_key (đã xử lý trước đó)",
            "created_at_vn": format_vn_datetime(existing.created_at),
        }

    # 2. Monthly budget check (100% VNĐ)
    budget = get_budget_summary(db)
    if budget["spent_month_vnd"] + unit_cost > budget["monthly_budget_vnd"]:
        log = ZNSLog(
            idempotency_key=idem_key,
            phone=normalized_phone,
            template_type=template_type,
            template_id=template_id,
            template_data_json=json.dumps(template_data, ensure_ascii=False),
            status="blocked",
            zalo_mode=settings.zalo_mode,
            message_id=None,
            cost_vnd=0,
            error_code="BUDGET_EXCEEDED",
            error_message=(
                f"Vượt ngân sách ZNS tháng ({budget['spent_month_vnd']:,}đ / "
                f"{budget['monthly_budget_vnd']:,}đ). Đã chặn gửi để bảo toàn ngân sách."
            ),
            created_by=created_by,
            created_at=now_vn_naive(),
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return {
            "id": log.id,
            "status": log.status,
            "zalo_mode": log.zalo_mode,
            "message_id": None,
            "cost_vnd": 0,
            "duplicate_skipped": False,
            "error_code": log.error_code,
            "error_message": log.error_message,
            "created_at_vn": format_vn_datetime(log.created_at),
        }

    # 3. Call Zalo Client (Sandbox or Production)
    access_token = _get_current_oa_access_token(db)
    result = send_zns_via_zalo(
        phone=normalized_phone,
        template_id=template_id,
        template_data=template_data,
        tracking_id=idem_key,
        access_token=access_token,
    )

    is_ok = bool(result.get("ok"))
    final_status = "sent" if is_ok else ("blocked" if result.get("error_code") == "BLOCKED_MISSING_ENV" else "failed")
    actual_cost = unit_cost if is_ok else 0

    log = ZNSLog(
        idempotency_key=idem_key,
        phone=normalized_phone,
        template_type=template_type,
        template_id=template_id,
        template_data_json=json.dumps(template_data, ensure_ascii=False),
        status=final_status,
        zalo_mode=str(result.get("zalo_mode") or settings.zalo_mode),
        message_id=result.get("message_id"),
        cost_vnd=actual_cost,
        error_code=result.get("error_code"),
        error_message=result.get("error_message"),
        created_by=created_by,
        created_at=now_vn_naive(),
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    return {
        "id": log.id,
        "status": log.status,
        "zalo_mode": log.zalo_mode,
        "message_id": log.message_id,
        "cost_vnd": log.cost_vnd,
        "duplicate_skipped": False,
        "error_code": log.error_code,
        "error_message": log.error_message,
        "created_at_vn": format_vn_datetime(log.created_at),
    }


def serialize_zns_log(log: ZNSLog) -> dict[str, Any]:
    try:
        data_dict = json.loads(log.template_data_json or "{}")
    except json.JSONDecodeError:
        data_dict = {}
    return {
        "id": log.id,
        "idempotency_key": log.idempotency_key,
        "phone": log.phone,
        "template_type": log.template_type,
        "template_id": log.template_id,
        "template_data": data_dict,
        "status": log.status,
        "zalo_mode": log.zalo_mode,
        "message_id": log.message_id,
        "cost_vnd": log.cost_vnd,
        "error_code": log.error_code,
        "error_message": log.error_message,
        "created_by": log.created_by,
        "created_at_vn": format_vn_datetime(log.created_at),
    }


def _normalize_row_keys(raw_row: dict[str, Any]) -> dict[str, str]:
    normalized: dict[str, str] = {}
    for k, v in raw_row.items():
        if k is None:
            continue
        key = str(k).strip().lower()
        key = COLUMN_ALIASES.get(key, key)
        normalized[key] = "" if v is None else str(v).strip()
    return normalized


def _parse_rows_from_file(filename: str, file_bytes: bytes) -> list[dict[str, str]]:
    lower_name = (filename or "").lower()
    if lower_name.endswith(".csv"):
        text = file_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        return [_normalize_row_keys(row) for row in reader if any(str(v or "").strip() for v in row.values())]

    if lower_name.endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        try:
            headers = [str(cell).strip() if cell is not None else "" for cell in next(rows_iter)]
        except StopIteration:
            return []
        parsed: list[dict[str, str]] = []
        for values in rows_iter:
            if not any(v is not None and str(v).strip() != "" for v in values):
                continue
            raw_row = {headers[i]: values[i] for i in range(min(len(headers), len(values))) if headers[i]}
            parsed.append(_normalize_row_keys(raw_row))
        return parsed

    raise ValueError("Chỉ hỗ trợ file định dạng .xlsx hoặc .csv")


def import_zns_batch(
    db: Session,
    filename: str,
    file_bytes: bytes,
    template_type: str,
    created_by: str,
) -> dict[str, Any]:
    """Import an Excel/CSV file and send ZNS messages row by row with idempotency & budget checks."""
    rows = _parse_rows_from_file(filename, file_bytes)
    sent_count = 0
    duplicate_count = 0
    failed_count = 0
    total_cost_vnd = 0
    items: list[dict[str, Any]] = []

    for idx, row in enumerate(rows, start=1):
        phone = row.get("phone", "")
        idem_key = row.get("idempotency_key") or None
        template_data = {k: v for k, v in row.items() if k not in {"phone", "idempotency_key"} and v != ""}
        try:
            res = send_zns_message(
                db=db,
                phone=phone,
                template_type=template_type,
                template_data=template_data,
                idempotency_key=idem_key,
                created_by=created_by,
            )
            if res["duplicate_skipped"]:
                duplicate_count += 1
            elif res["status"] == "sent":
                sent_count += 1
                total_cost_vnd += int(res["cost_vnd"])
            else:
                failed_count += 1
            items.append({"row": idx, "phone": phone, **res})
        except ValueError as exc:
            failed_count += 1
            items.append(
                {
                    "row": idx,
                    "phone": phone,
                    "status": "failed",
                    "zalo_mode": settings.zalo_mode,
                    "cost_vnd": 0,
                    "duplicate_skipped": False,
                    "error_code": "INVALID_PHONE",
                    "error_message": str(exc),
                }
            )

    return {
        "total_rows": len(rows),
        "sent_count": sent_count,
        "duplicate_count": duplicate_count,
        "failed_count": failed_count,
        "total_cost_vnd": total_cost_vnd,
        "items": items,
    }


def generate_template_xlsx(template_type: str) -> bytes:
    """Generate a ready-to-use .xlsx template file for ZNS batch import."""
    cols = TEMPLATE_COLUMNS.get(template_type, TEMPLATE_COLUMNS["appointment"])
    wb = Workbook()
    ws = wb.active
    ws.title = f"ZNS_{template_type}"

    header_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    ws.append(cols)
    for col_idx in range(1, len(cols) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        ws.column_dimensions[cell.column_letter].width = 24

    samples: dict[str, list[list[str]]] = {
        "appointment": [
            ["0901234567", "Nguyễn Văn An", "08:30 ngày 15/12/2026", "Khoa Nội Tổng Quát", "BS. Trần Minh", "APT-20261215-001"],
            ["0912345678", "Lê Thị Bình", "10:00 ngày 15/12/2026", "Khoa Dược Lâm Sàng", "DS. Phạm Hoa", "APT-20261215-002"],
        ],
        "result": [
            ["0901234567", "Nguyễn Văn An", "HS-2026-8891", "15/12/2026", settings.zalo_portal_url, "RES-20261215-001"],
            ["0912345678", "Lê Thị Bình", "HS-2026-8892", "15/12/2026", settings.zalo_portal_url, "RES-20261215-002"],
        ],
        "rating": [
            ["0901234567", "Nguyễn Văn An", "15/12/2026", "Khoa Nội Tổng Quát", "RAT-20261215-001"],
            ["0912345678", "Lê Thị Bình", "15/12/2026", "Khoa Xét Nghiệm", "RAT-20261215-002"],
        ],
    }
    for sample_row in samples.get(template_type, samples["appointment"]):
        ws.append(sample_row)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
