# Zalo OA Gateway — Y tế & Dược phẩm

Cổng kết nối **Zalo Official Account (OA ID `251005438065116569`)**, gửi tin nhắn **ZNS** tích hợp HIS/EMR & Excel/CSV, **Chatbot CSKH Y tế** dùng **AI Local Tầng 1 (`0đ`)**, và quản lý phiếu chuyển tiếp **Handover / Đánh giá thấp (1–3 sao)**.

## 1. Tính năng cốt lõi
- **Chế độ vận hành minh bạch (`sandbox` / `production`)**:
  - `sandbox`: Chạy đầy đủ luồng nghiệp vụ nội bộ và gắn cờ `"zalo_mode": "sandbox"` tường minh.
  - `production`: Kiểm tra Pre-flight đủ 6 biến Zalo (`ZALO_APP_ID`, `ZALO_APP_SECRET`, `ZALO_WEBHOOK_SECRET`, `ZNS_TEMPLATE_APPOINTMENT`, `ZNS_TEMPLATE_RESULT`, `ZNS_TEMPLATE_RATING`), nếu thiếu trả lỗi `BLOCKED_MISSING_ENV` (tuyệt đối không chạy ảo).
- **100% VNĐ & Idempotency**: Kiểm soát ngân sách ZNS theo tháng/ngày bằng `int` VNĐ, tự động chặn khi vượt hạn mức và chống gửi trùng qua `idempotency_key`.
- **AI Y tế Tầng 1 Local (`0đ`)**: Chỉ gọi AI nội viện (`Qwen Local` → `Gemma 4 Local` → `Ollama Local`), tuyệt đối không gọi Cloud AI; tự động fallback sang mẫu chuyên môn tĩnh + hướng dẫn gặp CSKH khi mất kết nối.
- **Chuẩn ngày giờ Việt Nam (GMT+7)**: Định dạng thống nhất `dd/mm/yyyy, hh:mm:ss` (24h).

## 2. Cài đặt & Khởi chạy nhanh

```powershell
# Tạo môi trường ảo và cài thư viện
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# Tạo cấu hình cục bộ (không commit lên Git)
Copy-Item .env.example .env.local

# Khởi chạy Gateway (mặc định http://127.0.0.1:8088)
.\start_gateway.ps1
```

Tài khoản mặc định (khởi tạo từ `.env.local` khi chạy lần đầu):
- **Admin**: `DEFAULT_ADMIN_USERNAME` / `DEFAULT_ADMIN_PASSWORD`
- **CSKH**: `DEFAULT_CSKH_USERNAME` / `DEFAULT_CSKH_PASSWORD`

## 3. Ví dụ gọi API từ HIS/EMR

```powershell
$headers = @{
    "X-HIS-API-Key" = "his-local-dev-key-2026"
    "Content-Type"  = "application/json"
}
$body = @{
    phone           = "0901234567"
    template_type   = "appointment"
    idempotency_key = "HIS-APT-20261215-001"
    template_data   = @{
        patient_name     = "Nguyễn Văn An"
        appointment_time = "08:30 ngày 15/12/2026"
        department       = "Khoa Nội Tổng Quát"
        doctor_name      = "BS. Trần Minh"
    }
} | ConvertTo-Json -Depth 4

Invoke-RestMethod -Uri "http://127.0.0.1:8088/api/his/zns/send" -Method Post -Headers $headers -Body $body
```

## 4. Chuyển sang chế độ Production
1. Điền đầy đủ các biến trong `.env.local`:
   - `ZALO_MODE=production`
   - `ZALO_APP_ID`, `ZALO_APP_SECRET`, `ZALO_WEBHOOK_SECRET`, `ZALO_INITIAL_REFRESH_TOKEN`
   - `ZNS_TEMPLATE_APPOINTMENT`, `ZNS_TEMPLATE_RESULT`, `ZNS_TEMPLATE_RATING`
   - Thay mới `APP_SECRET_KEY`, `HIS_API_KEY`, và mật khẩu quản trị.
2. Đăng nhập Dashboard bằng tài khoản `admin` → kiểm tra mục **Trạng thái OA & Pre-flight** → bấm **Làm mới Token OA** để lấy `access_token` thật từ Zalo OAuth v4.
3. Khai báo Webhook URL `https://<domain-cua-ban>/api/zalo/webhook` trên Zalo Developers với chữ ký `X-ZEvent-Signature`.
