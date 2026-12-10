"""3-Tier Zalo OA Follower Sync & HIS Patient Auto-Mapping Service."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import datetime
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import HISPatientRecord, OAFollowerCandidate, OATokenState
from app.services.oa_direct_service import upsert_patient_link
from app.services.zalo_client import fetch_oa_followers, send_request_user_info
from app.services.zns_service import normalize_vn_phone
from app.time_utils import format_vn_datetime, now_vn_naive

VN_PHONE_EXTRACT_RE = re.compile(r"(?<!\d)(?:0|\+?84)(?:3|5|7|8|9)\d{8}(?!\d)")

HIS_COLUMN_ALIASES: dict[str, str] = {
    "patient_code": "patient_code",
    "ma_bn": "patient_code",
    "ma_benh_nhan": "patient_code",
    "ma_ho_so": "patient_code",
    "code": "patient_code",
    "full_name": "full_name",
    "ho_ten": "full_name",
    "ten_benh_nhan": "full_name",
    "patient_name": "full_name",
    "name": "full_name",
    "phone": "phone",
    "sdt": "phone",
    "so_dien_thoai": "phone",
    "dien_thoai": "phone",
    "department": "department",
    "khoa_phong": "department",
    "chuyen_khoa": "department",
    "khoa": "department",
    "last_visit_at": "last_visit_at",
    "ngay_kham": "last_visit_at",
}


def normalize_vn_name(name: str) -> str:
    """Strip Vietnamese diacritics (including đ/Đ -> d), lowercase, and collapse spaces."""
    raw = (name or "").replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", raw)
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def _extract_vn_phone(text: str | None) -> str | None:
    if not text:
        return None
    m = VN_PHONE_EXTRACT_RE.search(str(text))
    if not m:
        return None
    try:
        return normalize_vn_phone(m.group(0))
    except ValueError:
        return None


def _parse_optional_datetime(raw: Any) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.replace(tzinfo=None)
    s = str(raw).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%d/%m/%Y, %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _get_current_oa_access_token(db: Session) -> str:
    token_state = db.scalar(select(OATokenState).where(OATokenState.oa_id == settings.zalo_oa_id))
    return token_state.access_token if token_state else ""


def serialize_his_patient(patient: HISPatientRecord) -> dict[str, Any]:
    return {
        "id": patient.id,
        "patient_code": patient.patient_code,
        "full_name": patient.full_name,
        "phone": patient.phone,
        "department": patient.department,
        "last_visit_vn": format_vn_datetime(patient.last_visit_at) if patient.last_visit_at else None,
        "updated_at_vn": format_vn_datetime(patient.updated_at),
    }


def serialize_candidate(candidate: OAFollowerCandidate) -> dict[str, Any]:
    return {
        "id": candidate.id,
        "zalo_user_id": candidate.zalo_user_id,
        "display_name": candidate.display_name,
        "shared_phone": candidate.shared_phone,
        "oa_notes": candidate.oa_notes,
        "match_status": candidate.match_status,
        "matched_patient_code": candidate.matched_patient_code,
        "matched_patient_name": candidate.matched_patient_name,
        "matched_patient_phone": candidate.matched_patient_phone,
        "match_score": candidate.match_score,
        "match_reason": candidate.match_reason,
        "info_requested_vn": format_vn_datetime(candidate.info_requested_at) if candidate.info_requested_at else None,
        "synced_at_vn": format_vn_datetime(candidate.synced_at),
    }


def get_mapping_summary(db: Session) -> dict[str, int]:
    total_his = int(db.scalar(select(func.count(HISPatientRecord.id))) or 0)
    total_followers = int(db.scalar(select(func.count(OAFollowerCandidate.id))) or 0)
    auto_mapped_phone = int(
        db.scalar(
            select(func.count(OAFollowerCandidate.id)).where(
                OAFollowerCandidate.match_status == "auto_mapped_phone"
            )
        )
        or 0
    )
    confirmed = int(
        db.scalar(
            select(func.count(OAFollowerCandidate.id)).where(
                OAFollowerCandidate.match_status == "confirmed"
            )
        )
        or 0
    )
    suggested_name = int(
        db.scalar(
            select(func.count(OAFollowerCandidate.id)).where(
                OAFollowerCandidate.match_status == "suggested_name"
            )
        )
        or 0
    )
    unmatched = int(
        db.scalar(
            select(func.count(OAFollowerCandidate.id)).where(
                OAFollowerCandidate.match_status == "unmatched"
            )
        )
        or 0
    )
    return {
        "total_his_patients": total_his,
        "total_followers": total_followers,
        "auto_mapped_phone": auto_mapped_phone,
        "confirmed": confirmed,
        "suggested_name": suggested_name,
        "unmatched": unmatched,
    }


def sync_his_patients(db: Session, patients: list[dict[str, Any]]) -> dict[str, int]:
    """Upsert HIS patient records by patient_code with normalized VN phone (84xxx) & name."""
    now = now_vn_naive()
    created_count = 0
    updated_count = 0

    for item in patients:
        code = str(item.get("patient_code") or "").strip()
        full_name = str(item.get("full_name") or "").strip()
        raw_phone = str(item.get("phone") or "").strip()
        department = str(item.get("department") or "").strip()
        last_visit = _parse_optional_datetime(item.get("last_visit_at"))

        if not code or not full_name or not raw_phone:
            raise ValueError("Mỗi hồ sơ HIS bắt buộc phải có patient_code, full_name và phone")

        norm_phone = normalize_vn_phone(raw_phone)
        norm_name = normalize_vn_name(full_name)

        existing = db.scalar(select(HISPatientRecord).where(HISPatientRecord.patient_code == code))
        if existing is not None:
            existing.full_name = full_name
            existing.normalized_name = norm_name
            existing.phone = norm_phone
            if department:
                existing.department = department
            if last_visit is not None:
                existing.last_visit_at = last_visit
            existing.updated_at = now
            updated_count += 1
        else:
            db.add(
                HISPatientRecord(
                    patient_code=code,
                    full_name=full_name,
                    normalized_name=norm_name,
                    phone=norm_phone,
                    department=department,
                    last_visit_at=last_visit,
                    updated_at=now,
                )
            )
            created_count += 1

    db.commit()
    return {
        "synced_count": created_count + updated_count,
        "created_count": created_count,
        "updated_count": updated_count,
    }


def _normalize_header(raw: Any) -> str:
    norm = normalize_vn_name(str(raw or ""))
    key = re.sub(r"[^a-z0-9]+", "_", norm).strip("_")
    return HIS_COLUMN_ALIASES.get(key, key)


def import_his_patients_file(db: Session, filename: str, content: bytes) -> dict[str, int]:
    """Import HIS patients from .xlsx (openpyxl) or .csv (UTF-8 / UTF-8-SIG)."""
    lower_name = (filename or "").lower()
    raw_rows: list[dict[str, Any]] = []

    if lower_name.endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(content), data_only=True)
        ws = wb.active
        rows_iter = list(ws.iter_rows(values_only=True))
        if not rows_iter:
            raise ValueError("File Excel không có dữ liệu")
        headers = [_normalize_header(h) for h in rows_iter[0]]
        for row_vals in rows_iter[1:]:
            if all(v is None or str(v).strip() == "" for v in row_vals):
                continue
            row_dict: dict[str, Any] = {}
            for idx, val in enumerate(row_vals):
                if idx < len(headers) and headers[idx]:
                    row_dict[headers[idx]] = "" if val is None else str(val).strip()
            raw_rows.append(row_dict)
    elif lower_name.endswith(".csv"):
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("utf-8", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValueError("File CSV thiếu dòng tiêu đề cột")
        for row in reader:
            if not row or all(not (v or "").strip() for v in row.values()):
                continue
            normalized_row = {_normalize_header(k): (v or "").strip() for k, v in row.items() if k is not None}
            raw_rows.append(normalized_row)
    else:
        raise ValueError("Chỉ hỗ trợ file định dạng .xlsx hoặc .csv")

    total_rows = len(raw_rows)
    valid_patients: list[dict[str, Any]] = []
    skipped_count = 0

    for r in raw_rows:
        code = str(r.get("patient_code") or "").strip()
        full_name = str(r.get("full_name") or "").strip()
        raw_phone = str(r.get("phone") or "").strip()
        if not code or not full_name or not raw_phone:
            skipped_count += 1
            continue
        try:
            normalize_vn_phone(raw_phone)
        except ValueError:
            skipped_count += 1
            continue
        valid_patients.append(
            {
                "patient_code": code,
                "full_name": full_name,
                "phone": raw_phone,
                "department": str(r.get("department") or "").strip(),
                "last_visit_at": r.get("last_visit_at"),
            }
        )

    synced_count = 0
    if valid_patients:
        sync_res = sync_his_patients(db, valid_patients)
        synced_count = sync_res["synced_count"]

    return {
        "total_rows": total_rows,
        "synced_count": synced_count,
        "skipped_count": skipped_count,
    }


def build_his_patients_template_xlsx() -> bytes:
    """Generate a ready-to-use .xlsx template for uploading HIS patient lists."""
    wb = Workbook()
    ws = wb.active
    ws.title = "HIS_Patients"

    headers = ["patient_code", "full_name", "phone", "department"]
    ws.append(headers)

    header_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    sample_rows = [
        ["BN2026201", "Nguyễn Minh Khang", "0901122334", "Khoa Nội tổng quát"],
        ["BN2026202", "Trần Thảo Vy", "0912233445", "Khoa Sản"],
    ]
    for srow in sample_rows:
        ws.append(srow)

    for col_letter, width in (("A", 18), ("B", 28), ("C", 18), ("D", 26)):
        ws.column_dimensions[col_letter].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _score_name_match(follower_norm: str, patient_norm: str) -> tuple[int, str]:
    """Compute fuzzy Vietnamese diacritic-insensitive name similarity score (0..95)."""
    if not follower_norm or not patient_norm:
        return 0, ""

    if follower_norm == patient_norm:
        return 95, "Khớp tuyệt đối họ tên không dấu với hồ sơ HIS"

    f_tokens = [t for t in re.findall(r"[a-z0-9]+", follower_norm) if len(t) >= 2]
    p_tokens = [t for t in re.findall(r"[a-z0-9]+", patient_norm) if len(t) >= 2]
    f_set = set(f_tokens)
    p_set = set(p_tokens)
    overlap = len(f_set & p_set)

    if len(follower_norm) >= 5 and len(patient_norm) >= 5 and (
        follower_norm in patient_norm or patient_norm in follower_norm
    ):
        if overlap >= 2 or min(len(f_tokens), len(p_tokens)) >= 2:
            return 86, "Họ tên Zalo trùng khớp chuỗi con với hồ sơ HIS"

    if overlap >= 2:
        min_len = min(len(f_set), len(p_set))
        max_len = max(len(f_set), len(p_set))
        if overlap == min_len:
            score = 88
        else:
            ratio = overlap / max_len if max_len else 0.0
            score = int(round(75 + ratio * 13))
            score = max(75, min(88, score))
        return score, f"Trùng {overlap} từ trong họ tên không dấu với hồ sơ HIS"

    return 0, ""


def sync_followers_and_automap(db: Session) -> dict[str, Any]:
    """
    Pull followers from Zalo OA and execute 3-tier HIS auto-mapping:
    - Tier 1: shared_phone (or VN phone extracted from oa_notes) == his_patients.phone -> auto_mapped_phone (100) + upsert_patient_link
    - Tier 3: diacritic-insensitive name match (>= 70) -> suggested_name (75..95)
    - Otherwise -> unmatched
    """
    now = now_vn_naive()
    access_token = _get_current_oa_access_token(db)
    fetch_res = fetch_oa_followers(offset=0, count=50, access_token=access_token)

    zalo_mode = str(fetch_res.get("zalo_mode") or settings.zalo_mode)
    if not fetch_res.get("ok"):
        return {
            "zalo_mode": zalo_mode,
            "total_followers": 0,
            "auto_mapped_phone": 0,
            "suggested_name": 0,
            "unmatched": 0,
            "error_code": fetch_res.get("error_code"),
            "error_message": fetch_res.get("error_message"),
            "synced_at_vn": format_vn_datetime(now),
        }

    followers = fetch_res.get("followers") or []
    all_patients = db.scalars(select(HISPatientRecord)).all()
    patients_by_phone: dict[str, HISPatientRecord] = {p.phone: p for p in all_patients if p.phone}

    auto_mapped_count = 0
    suggested_count = 0
    unmatched_count = 0

    for item in followers:
        uid = str(item.get("zalo_user_id") or "").strip()
        if not uid:
            continue
        display_name = str(item.get("display_name") or "").strip() or f"Zalo User {uid[-4:]}"
        norm_name = normalize_vn_name(display_name)
        avatar_url = item.get("avatar_url")
        oa_notes = str(item.get("oa_notes") or "").strip()

        raw_shared = item.get("shared_phone")
        norm_phone: str | None = None
        if raw_shared:
            try:
                norm_phone = normalize_vn_phone(str(raw_shared))
            except ValueError:
                norm_phone = _extract_vn_phone(str(raw_shared))
        if not norm_phone and oa_notes:
            norm_phone = _extract_vn_phone(oa_notes)

        candidate = db.scalar(select(OAFollowerCandidate).where(OAFollowerCandidate.zalo_user_id == uid))
        if candidate is None:
            candidate = OAFollowerCandidate(
                zalo_user_id=uid,
                display_name=display_name,
                normalized_name=norm_name,
                avatar_url=avatar_url,
                shared_phone=norm_phone,
                oa_notes=oa_notes,
                match_status="unmatched",
                synced_at=now,
                updated_at=now,
            )
            db.add(candidate)
            db.flush()
        else:
            candidate.display_name = display_name
            candidate.normalized_name = norm_name
            if avatar_url:
                candidate.avatar_url = avatar_url
            if norm_phone:
                candidate.shared_phone = norm_phone
            candidate.oa_notes = oa_notes
            candidate.synced_at = now
            candidate.updated_at = now

        effective_phone = norm_phone or candidate.shared_phone

        # Tier 1: Exact phone match with HIS
        if effective_phone and effective_phone in patients_by_phone:
            his_patient = patients_by_phone[effective_phone]
            if candidate.match_status != "confirmed":
                candidate.match_status = "auto_mapped_phone"
                candidate.matched_patient_code = his_patient.patient_code
                candidate.matched_patient_name = his_patient.full_name
                candidate.matched_patient_phone = his_patient.phone
                candidate.match_score = 100
                candidate.match_reason = (
                    f"Tầng 1: Khớp SĐT chia sẻ ({his_patient.phone}) với hồ sơ HIS {his_patient.patient_code}"
                )
            db.commit()
            upsert_patient_link(
                db=db,
                zalo_user_id=uid,
                phone=his_patient.phone,
                patient_code=his_patient.patient_code,
                display_name=his_patient.full_name or display_name,
                is_follower=True,
                touch_interaction=False,
            )
            if candidate.match_status == "auto_mapped_phone":
                auto_mapped_count += 1
            continue

        # Preserve already confirmed / auto_mapped_phone / ignored candidates
        if candidate.match_status in ("confirmed", "auto_mapped_phone", "ignored"):
            if candidate.match_status == "auto_mapped_phone":
                auto_mapped_count += 1
            continue

        # Tier 3: Diacritic-insensitive name similarity matching
        best_patient: HISPatientRecord | None = None
        best_score = 0
        best_reason = ""
        for p in all_patients:
            score, reason = _score_name_match(norm_name, p.normalized_name)
            if score > best_score:
                best_score = score
                best_patient = p
                best_reason = reason

        if best_patient is not None and best_score >= 70:
            candidate.match_status = "suggested_name"
            candidate.matched_patient_code = best_patient.patient_code
            candidate.matched_patient_name = best_patient.full_name
            candidate.matched_patient_phone = best_patient.phone
            candidate.match_score = best_score
            candidate.match_reason = f"Tầng 3: {best_reason}"
            suggested_count += 1
        else:
            candidate.match_status = "unmatched"
            candidate.matched_patient_code = None
            candidate.matched_patient_name = None
            candidate.matched_patient_phone = None
            candidate.match_score = 0
            candidate.match_reason = "Chưa chia sẻ SĐT và chưa tìm thấy tên tương ứng trong HIS"
            unmatched_count += 1

    db.commit()

    return {
        "zalo_mode": zalo_mode,
        "total_followers": len(followers),
        "auto_mapped_phone": auto_mapped_count,
        "suggested_name": suggested_count,
        "unmatched": unmatched_count,
        "error_code": None,
        "error_message": None,
        "synced_at_vn": format_vn_datetime(now),
    }


def confirm_candidate_mapping(
    db: Session,
    candidate_id: int,
    patient_code: str | None = None,
    phone: str | None = None,
) -> OAFollowerCandidate:
    """Confirm a follower candidate mapping and create/update PatientOALink."""
    candidate = db.get(OAFollowerCandidate, candidate_id)
    if candidate is None:
        raise LookupError("Không tìm thấy ứng viên Follower")

    req_code = (patient_code or "").strip() or None
    req_phone = (phone or "").strip() or None

    his_patient: HISPatientRecord | None = None
    lookup_code = req_code or candidate.matched_patient_code
    if lookup_code:
        his_patient = db.scalar(
            select(HISPatientRecord).where(func.upper(HISPatientRecord.patient_code) == lookup_code.upper())
        )

    effective_phone_raw = (
        req_phone
        or (his_patient.phone if his_patient else None)
        or candidate.matched_patient_phone
        or candidate.shared_phone
    )
    if not effective_phone_raw:
        raise ValueError("Cần cung cấp số điện thoại hoặc mã bệnh nhân HIS hợp lệ để xác nhận liên kết")

    norm_phone = normalize_vn_phone(effective_phone_raw)
    if his_patient is None:
        his_patient = db.scalar(select(HISPatientRecord).where(HISPatientRecord.phone == norm_phone))

    effective_code = req_code or (his_patient.patient_code if his_patient else candidate.matched_patient_code)
    effective_name = (
        (his_patient.full_name if his_patient else None)
        or candidate.matched_patient_name
        or candidate.display_name
    )

    now = now_vn_naive()
    candidate.match_status = "confirmed"
    candidate.matched_patient_code = effective_code
    candidate.matched_patient_name = effective_name
    candidate.matched_patient_phone = norm_phone
    candidate.match_score = 100
    candidate.match_reason = (
        f"CSKH đã xác nhận liên kết với hồ sơ {effective_code} ({norm_phone})"
        if effective_code
        else f"CSKH đã xác nhận liên kết với SĐT {norm_phone}"
    )
    candidate.updated_at = now
    db.commit()

    upsert_patient_link(
        db=db,
        zalo_user_id=candidate.zalo_user_id,
        phone=norm_phone,
        patient_code=effective_code,
        display_name=effective_name,
        is_follower=True,
        touch_interaction=False,
    )
    db.refresh(candidate)
    return candidate


def request_follower_info(db: Session, candidate_id: int) -> dict[str, Any]:
    """Send Zalo OA request_user_info card to follower and record info_requested_at."""
    candidate = db.get(OAFollowerCandidate, candidate_id)
    if candidate is None:
        raise LookupError("Không tìm thấy ứng viên Follower")

    access_token = _get_current_oa_access_token(db)
    send_res = send_request_user_info(
        zalo_user_id=candidate.zalo_user_id,
        access_token=access_token,
    )
    info_requested_vn: str | None = (
        format_vn_datetime(candidate.info_requested_at) if candidate.info_requested_at else None
    )
    if send_res.get("ok"):
        now = now_vn_naive()
        candidate.info_requested_at = now
        candidate.updated_at = now
        db.commit()
        info_requested_vn = format_vn_datetime(now)

    return {
        "ok": bool(send_res.get("ok")),
        "zalo_mode": str(send_res.get("zalo_mode") or settings.zalo_mode),
        "message_id": send_res.get("message_id"),
        "error_code": send_res.get("error_code"),
        "error_message": send_res.get("error_message"),
        "info_requested_vn": info_requested_vn,
    }


def ignore_candidate(db: Session, candidate_id: int) -> OAFollowerCandidate:
    """Mark a follower candidate as ignored."""
    candidate = db.get(OAFollowerCandidate, candidate_id)
    if candidate is None:
        raise LookupError("Không tìm thấy ứng viên Follower")
    candidate.match_status = "ignored"
    candidate.updated_at = now_vn_naive()
    db.commit()
    db.refresh(candidate)
    return candidate


def handle_user_submit_info(
    db: Session,
    zalo_user_id: str,
    phone: str,
    name: str | None = None,
) -> dict[str, Any]:
    """
    Tier 2 Webhook handler (event_name == 'user_submit_info'):
    Normalize phone -> match HIS patient -> upsert PatientOALink -> update OAFollowerCandidate to auto_mapped_phone (100).
    """
    uid = (zalo_user_id or "").strip()
    if not uid:
        raise ValueError("zalo_user_id không được để trống")

    norm_phone = normalize_vn_phone(phone)
    his_patient = db.scalar(select(HISPatientRecord).where(HISPatientRecord.phone == norm_phone))
    patient_code = his_patient.patient_code if his_patient else None
    clean_name = (name or "").strip()
    effective_name = (his_patient.full_name if his_patient else None) or clean_name or f"Bệnh nhân {norm_phone[-4:]}"

    link = upsert_patient_link(
        db=db,
        zalo_user_id=uid,
        phone=norm_phone,
        patient_code=patient_code,
        display_name=effective_name,
        is_follower=True,
        touch_interaction=True,
    )

    now = now_vn_naive()
    candidate = db.scalar(select(OAFollowerCandidate).where(OAFollowerCandidate.zalo_user_id == uid))
    if candidate is None:
        candidate = OAFollowerCandidate(
            zalo_user_id=uid,
            display_name=clean_name or effective_name,
            normalized_name=normalize_vn_name(clean_name or effective_name),
            shared_phone=norm_phone,
            oa_notes="Bệnh nhân tự chia sẻ thông tin qua Webhook user_submit_info",
            match_status="auto_mapped_phone",
            matched_patient_code=patient_code,
            matched_patient_name=his_patient.full_name if his_patient else effective_name,
            matched_patient_phone=norm_phone,
            match_score=100,
            match_reason=(
                f"Tầng 2: Khớp SĐT bệnh nhân chia sẻ ({norm_phone}) với hồ sơ HIS {patient_code}"
                if patient_code
                else f"Tầng 2: Bệnh nhân chia sẻ SĐT ({norm_phone}) — đã liên kết Zalo OA"
            ),
            synced_at=now,
            updated_at=now,
        )
        db.add(candidate)
    else:
        if clean_name:
            candidate.display_name = clean_name
            candidate.normalized_name = normalize_vn_name(clean_name)
        candidate.shared_phone = norm_phone
        candidate.match_status = "auto_mapped_phone"
        candidate.matched_patient_code = patient_code or candidate.matched_patient_code
        candidate.matched_patient_name = his_patient.full_name if his_patient else effective_name
        candidate.matched_patient_phone = norm_phone
        candidate.match_score = 100
        candidate.match_reason = (
            f"Tầng 2: Khớp SĐT bệnh nhân chia sẻ ({norm_phone}) với hồ sơ HIS {patient_code}"
            if patient_code
            else f"Tầng 2: Bệnh nhân chia sẻ SĐT ({norm_phone}) — đã liên kết Zalo OA"
        )
        candidate.updated_at = now

    db.commit()
    db.refresh(candidate)

    return {
        "zalo_user_id": uid,
        "phone": norm_phone,
        "patient_code": patient_code,
        "patient_name": effective_name,
        "his_matched": his_patient is not None,
        "candidate_id": candidate.id,
        "link_id": link.id,
    }
