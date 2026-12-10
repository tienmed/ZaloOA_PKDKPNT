---
description: Quy tắc kiến trúc, bảo mật và vận hành bắt buộc cho dự án Zalo OA Gateway (OA 251005438065116569 - Y tế & Dược phẩm)
---

# Zalo OA Gateway — Project Rules & Learnings (OneDrive Sync)

1. **Đường dẫn động & Cách ly `.venv` ngoài OneDrive**:
   - Không hardcode đường dẫn tuyệt đối có tên tài khoản Windows; dùng `Path(__file__).resolve().parent.parent` (Python) và `$PSScriptRoot` / `$env:LOCALAPPDATA` (PowerShell).
   - Môi trường ảo Python mặc định đặt tại `%LOCALAPPDATA%\ZaloOAGateway\.venv` để tránh OneDrive đồng bộ hàng nghìn file thư viện.
2. **Bảo mật `.env.local` ngoài Git**:
   - Mọi khóa Zalo Developers (`ZALO_APP_ID`, `ZALO_APP_SECRET`, `ZALO_WEBHOOK_SECRET`, `ZALO_INITIAL_REFRESH_TOKEN`), `HIS_API_KEY`, và `APP_SECRET_KEY` chỉ lưu trong `.env.local` (bị chặn bởi `.gitignore`).
   - Chế độ `ZALO_MODE=production` bắt buộc chạy Pre-flight Check (`BLOCKED_MISSING_ENV` nếu thiếu biến), tuyệt đối không silent mock.
3. **AI Tầng 1 Local cho Y tế (`0đ`)**:
   - Chatbot CSKH chỉ kết nối AI Local nội viện (`Qwen` → `Gemma 4` → `Ollama`) trong `app/services/ai_local.py`; tuyệt đối không gọi Cloud AI cho dữ liệu bệnh nhân.
   - Khi AI Local lỗi/timeout phải tự động fallback về mẫu chuyên môn tĩnh + gợi ý chuyển nhân viên trực.
4. **Chuẩn Hiển Thị & Kiểm Soát Chi Phí**:
   - 100% chi phí ZNS và ngân sách tính bằng **VNĐ (đ)** kèm `idempotency_key` chống gửi trùng.
   - Mọi ngày giờ hiển thị theo GMT+7 `dd/mm/yyyy, hh:mm:ss` (24h `00..23`); bộ chọn ngày sử dụng lịch **Thứ 2 đầu tuần (`T2 → CN`)**, không dùng `<input type="date">` native.
5. **Bài học kiểm thử Contract Frontend ↔ Backend**:
   - Khi Backend trả object lồng nhau (`counts.*`, `preflight.*`, `token.*`), Frontend phải đọc đúng tầng khóa tương ứng và luôn được thẩm định độc lập trước khi đóng task.
