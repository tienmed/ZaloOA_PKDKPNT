"""FastAPI application entrypoint, lifespan seeding, static serving, and health endpoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from app.auth import hash_password
from app.config import STATIC_DIR, settings
from app.database import SessionLocal, init_db
from app.models import FAQItem, HISPatientRecord, OATokenState, PatientOALink, User
from app.routers import (
    auth_router,
    faq_router,
    handover_router,
    mapping_router,
    oa_direct_router,
    oa_router,
    webhook_router,
    zns_router,
)
from app.services.mapping_service import normalize_vn_name
from app.time_utils import format_vn_datetime, now_vn_naive


def _seed_initial_data() -> None:
    """Safely seed default users, 6 medical FAQs, and OA token state if missing."""
    now = now_vn_naive()
    with SessionLocal() as db:
        # 1. Seed default users if table is empty
        user_count = int(db.scalar(select(func.count(User.id))) or 0)
        if user_count == 0:
            db.add_all(
                [
                    User(
                        username=settings.default_admin_username,
                        full_name="Quản trị viên Hệ thống",
                        role="admin",
                        password_hash=hash_password(settings.default_admin_password),
                        is_active=True,
                        created_at=now,
                    ),
                    User(
                        username=settings.default_cskh_username,
                        full_name="Nhân viên CSKH Y tế",
                        role="cskh",
                        password_hash=hash_password(settings.default_cskh_password),
                        is_active=True,
                        created_at=now,
                    ),
                ]
            )
            db.commit()

        # 2. Seed 6 realistic Vietnamese medical FAQs if table is empty
        faq_count = int(db.scalar(select(func.count(FAQItem.id))) or 0)
        if faq_count == 0:
            default_faqs = [
                FAQItem(
                    category="Lịch khám",
                    question="Giờ làm việc và giờ khám bệnh của cơ sở là khi nào?",
                    keywords="gio kham, gio lam viec, may gio mo cua, thu 7, chu nhat, lich lam viec",
                    answer=(
                        f"{settings.zalo_facility_name} tiếp nhận khám bệnh từ Thứ 2 đến Thứ 7: "
                        f"Sáng 07:00 - 11:30, Chiều 13:30 - 17:00 (Khám ngoài giờ/Cấp cứu trực 24/7). "
                        f"Hotline hỗ trợ: {settings.zalo_hotline}."
                    ),
                    is_active=True,
                    sort_order=1,
                    created_at=now,
                    updated_at=now,
                ),
                FAQItem(
                    category="BHYT",
                    question="Thủ tục khám Bảo hiểm y tế (BHYT) cần mang theo giấy tờ gì?",
                    keywords="bhyt, bao hiem y te, the bao hiem, vssid, cccd, giay chuyen tuyen, thu tuc",
                    answer=(
                        "Khi đi khám BHYT, Quý khách vui lòng mang theo CCCD gắn chip (hoặc ứng dụng VNeID/VssID đã tích hợp thẻ BHYT) "
                        "và giấy chuyển tuyến/giấy hẹn tái khám (nếu có). Quầy tiếp đón BHYT hỗ trợ tra cứu trực tuyến nhanh chóng."
                    ),
                    is_active=True,
                    sort_order=2,
                    created_at=now,
                    updated_at=now,
                ),
                FAQItem(
                    category="Xét nghiệm",
                    question="Cần chuẩn bị gì trước khi đi xét nghiệm máu và siêu âm bụng?",
                    keywords="xet nghiem mau, nhin an, lay mau, sieu am, chuan bi, xet nghiem",
                    answer=(
                        "Để kết quả xét nghiệm máu (đường huyết, mỡ máu, men gan) chính xác, Quý khách cần nhịn ăn 8-10 giờ "
                        "trước khi lấy mẫu, chỉ uống nước lọc, tránh cà phê/rượu bia/nước ngọt. "
                        "Nếu có siêu âm ổ bụng tổng quát, vui lòng uống đủ nước và nhịn tiểu khoảng 30-45 phút trước khi siêu âm."
                    ),
                    is_active=True,
                    sort_order=3,
                    created_at=now,
                    updated_at=now,
                ),
                FAQItem(
                    category="Kết quả KSK",
                    question="Làm sao để tra cứu kết quả khám sức khỏe (KSK) và xét nghiệm online?",
                    keywords="tra cuu ket qua, ket qua ksk, ket qua xet nghiem, ma ho so, xem ket qua",
                    answer=(
                        f"Quý khách có thể tra cứu kết quả khám sức khỏe và xét nghiệm trực tuyến tại cổng: {settings.zalo_portal_url} "
                        f"bằng Mã hồ sơ và Số điện thoại đã đăng ký (hoặc nhấn trực tiếp vào liên kết trong tin nhắn ZNS trả kết quả)."
                    ),
                    is_active=True,
                    sort_order=4,
                    created_at=now,
                    updated_at=now,
                ),
                FAQItem(
                    category="Đặt lịch",
                    question="Cách đặt lịch khám trước hoặc đổi giờ hẹn khám như thế nào?",
                    keywords="dat lich, doi lich, huy lich, hen kham, dang ky kham",
                    answer=(
                        f"Quý khách có thể đặt hoặc đổi lịch khám bằng cách nhắn trực tiếp họ tên, số điện thoại, chuyên khoa và khung giờ mong muốn "
                        f"tại đây (gõ 'gặp nhân viên' để CSKH xác nhận ngay) hoặc gọi Hotline {settings.zalo_hotline}."
                    ),
                    is_active=True,
                    sort_order=5,
                    created_at=now,
                    updated_at=now,
                ),
                FAQItem(
                    category="Chi phí",
                    question="Bảng giá khám bệnh và các hình thức thanh toán hiện có?",
                    keywords="bang gia, chi phi, gia kham, thanh toan, chuyen khoan, quet ma qr",
                    answer=(
                        "Bảng giá dịch vụ y tế được niêm yết công khai tại quầy tiếp đón và trên cổng thông tin nội viện. "
                        "Cơ sở hỗ trợ thanh toán linh hoạt bằng tiền mặt, thẻ ATM/Visa/Mastercard và chuyển khoản QR ngân hàng (VietQR)."
                    ),
                    is_active=True,
                    sort_order=6,
                    created_at=now,
                    updated_at=now,
                ),
            ]
            db.add_all(default_faqs)
            db.commit()

        # 3. Ensure OATokenState exists for configured OA ID
        oa_state = db.scalar(select(OATokenState).where(OATokenState.oa_id == settings.zalo_oa_id))
        if oa_state is None:
            is_sandbox = settings.zalo_mode == "sandbox"
            db.add(
                OATokenState(
                    oa_id=settings.zalo_oa_id,
                    oa_name=settings.zalo_oa_name,
                    access_token="sbx_at_initial_demo_token_2026" if is_sandbox else "",
                    refresh_token="sbx_rt_initial_demo_token_2026" if is_sandbox else settings.zalo_initial_refresh_token,
                    expires_at=(now + timedelta(hours=25)) if is_sandbox else None,
                    last_refreshed_at=now if is_sandbox else None,
                    status="sandbox_active" if is_sandbox else "unconfigured",
                    auto_refresh_enabled=True,
                )
            )
            db.commit()

        # 4. Seed 2 sample PatientOALink records if table is empty
        link_count = int(db.scalar(select(func.count(PatientOALink.id))) or 0)
        if link_count == 0:
            db.add_all(
                [
                    PatientOALink(
                        zalo_user_id="zalo_bn_001",
                        phone="84901234567",
                        patient_code="BN2026001",
                        display_name="Nguyễn Văn An",
                        is_follower=True,
                        last_interaction_at=now,
                        created_at=now,
                        updated_at=now,
                    ),
                    PatientOALink(
                        zalo_user_id="zalo_bn_002",
                        phone="84912345678",
                        patient_code="BN2026002",
                        display_name="Trần Thị Bình",
                        is_follower=True,
                        last_interaction_at=now - timedelta(hours=72),
                        created_at=now,
                        updated_at=now,
                    ),
                ]
            )
            db.commit()

        # 5. Seed 4 sample HISPatientRecord entries if table is empty
        his_count = int(db.scalar(select(func.count(HISPatientRecord.id))) or 0)
        if his_count == 0:
            db.add_all(
                [
                    HISPatientRecord(
                        patient_code="BN2026101",
                        full_name="Lê Minh Cường",
                        normalized_name=normalize_vn_name("Lê Minh Cường"),
                        phone="84909111222",
                        department="Khoa Nội tổng quát",
                        last_visit_at=now - timedelta(days=2),
                        updated_at=now,
                    ),
                    HISPatientRecord(
                        patient_code="BN2026102",
                        full_name="Phạm Thị Dung",
                        normalized_name=normalize_vn_name("Phạm Thị Dung"),
                        phone="84918222333",
                        department="Khoa Nhi",
                        last_visit_at=now - timedelta(days=5),
                        updated_at=now,
                    ),
                    HISPatientRecord(
                        patient_code="BN2026103",
                        full_name="Hoàng Văn Em",
                        normalized_name=normalize_vn_name("Hoàng Văn Em"),
                        phone="84933444555",
                        department="Khoa Tim mạch",
                        last_visit_at=now - timedelta(days=10),
                        updated_at=now,
                    ),
                    HISPatientRecord(
                        patient_code="BN2026104",
                        full_name="Nguyễn Thị Phương",
                        normalized_name=normalize_vn_name("Nguyễn Thị Phương"),
                        phone="84977888999",
                        department="Khám sức khỏe định kỳ",
                        last_visit_at=now - timedelta(days=1),
                        updated_at=now,
                    ),
                ]
            )
            db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    _ = app
    init_db()
    _seed_initial_data()
    yield


app = FastAPI(
    title="Zalo OA Gateway — Y tế & Dược phẩm",
    description="Cổng tích hợp Zalo OA, ZNS, Chatbot AI Local Tầng 1 (0đ) và CSKH Handover cho cơ sở Y tế.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(auth_router.router)
app.include_router(zns_router.router)
app.include_router(webhook_router.router)
app.include_router(handover_router.router)
app.include_router(faq_router.router)
app.include_router(oa_router.router)
app.include_router(oa_direct_router.router)
app.include_router(mapping_router.router)

STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/health", tags=["System"])
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "zalo_mode": settings.zalo_mode,
        "server_time_vn": format_vn_datetime(now_vn_naive()),
    }


@app.get("/", include_in_schema=False)
def serve_index():
    index_file = STATIC_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(str(index_file))
    return JSONResponse(
        {
            "service": "Zalo OA Gateway",
            "oa_id": settings.zalo_oa_id,
            "zalo_mode": settings.zalo_mode,
            "docs_url": "/docs",
            "health_url": "/health",
        }
    )
