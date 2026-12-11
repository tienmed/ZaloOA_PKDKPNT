# Ghi chú Bàn giao & Tạm dừng Dự án — Zalo OA Gateway (PKĐK Trường ĐHYK PNT)

- **Ngày tạm dừng:** `11/12/2026, 07:39:27` (GMT+7)
- **Trạng thái:** **TẠM DỪNG CHỜ NÂNG CẤP GÓI ZALO OA** *(toàn bộ hạ tầng mã nguồn, Vercel, Google Sheet và Poster A5 đã hoàn thiện và sẵn sàng kích hoạt trong 5 phút)*.
- **Lý do tạm dừng:** Zalo OA **Phòng khám đa khoa Trường ĐHYK PNT** (`OA ID: 251005438065116569`, đã có tích vàng xác thực) hiện đang dùng **gói Cơ bản**, bị giới hạn số lượng ứng dụng API được cấp quyền (`error_code: -14084 — App authorization limit reached`, hiện slot duy nhất đang gắn với `Fchat Chatbot` — App ID `1283468277219876758`) và một số tính năng nâng cao (Menu, Nhãn, API `request_user_info` / CSKH).

---

## 1. Những gì ĐÃ triển khai & xác minh hoạt động

### 1.1. Hạ tầng Mã nguồn, GitHub & Vercel Production
- **Repository GitHub:** `https://github.com/tienmed/ZaloOA_PKDKPNT` (nhánh `main`).
- **Vercel Production:** `https://zalooapkdkpnt.vercel.app/` (`HTTP 200 OK`, `/health` trả `zalo_mode: "production"`).
- **Cấu hình Serverless:** Đã hoàn thiện `vercel.json` (`@vercel/python` `builds` + `routes`), `api/index.py`, tự chuẩn hóa `DATABASE_URL` (`postgres://` / `postgresql://` → `postgresql+psycopg2://` + `pool_pre_ping=True`) và fallback `/tmp/gateway.db` khi chưa gắn Postgres.
- **Bảo mật:** `.env.local`, `data/*.db`, `logs/`, `graphify-out/cache/` được chặn tuyệt đối bởi `.gitignore` (đã kiểm tra `git check-ignore`).
- **Kiểm thử tự động:** **29/29 unit & integration tests PASS** (`tests/test_gateway.py`).

### 1.2. Kết nối Zalo Developers (`PKDKPNTWebappOA` — App ID `298274064187995171`)
- **Xác thực tên miền (Domain Verification):** **ĐÃ HOÀN TẤT** (`https://zalooapkdkpnt.vercel.app` đã gắn thẻ `<meta name="zalo-platform-site-verification" ... />` trong `app/static/index.html` và đã có dấu tích xanh trên Zalo Developers).
- **Webhook HTTPS:** `https://zalooapkdkpnt.vercel.app/api/zalo/webhook` đã vượt qua bước **Kiểm tra `HTTP 200 OK`** trên Zalo Developers (hỗ trợ cả `GET` ping, `POST` test probe và xác thực chặt chữ ký `X-ZEvent-Signature` cho sự kiện thật).
- **Đã lưu `ZALO_APP_ID` & `ZALO_APP_SECRET`** an toàn trong `.env.local` (ngoài Git) và trên Vercel Environment Variables.

### 1.3. Luồng Quét QR → Quan tâm → Chia sẻ SĐT Zalo mặc định & Đồng bộ Google Sheet
- **Dịch vụ QR & Tự động gửi thẻ xin SĐT (`app/services/qr_service.py`):**
  - Tạo mã QR chuẩn `https://zalo.me/251005438065116569` (thư viện `segno`, mức sửa lỗi cao `H`, xuất **PNG nét cao** & **SVG vector**).
  - Tự động gửi thẻ **`request_user_info`** ngay khi nhận sự kiện Webhook `event_name == "follow"` (Zalo điền sẵn SĐT tài khoản Zalo của khách, chỉ cần bấm 1 nút **Chia sẻ**, có công tắc bật/tắt & tùy chỉnh nội dung trong bảng `app_settings`).
  - Tự động nhận sự kiện `user_submit_info` để lưu SĐT thật và ghép tự động với hồ sơ bệnh nhân HIS (3 tầng ghép).
- **Dashboard QR Quầy Tiếp Đón (`app/static/index.html`, `app/static/app.js`, `app/static/styles.css`):**
  - Tab **📱 QR Quầy, Tag & OA**: xem trước Standee trực tiếp, tải QR PNG/SVG, in Standee A5, cấu hình thẻ xin SĐT và nút **🧪 Mô phỏng quét QR → Quan tâm** 1-click.
- **Đồng bộ tự động sang Google Sheet (`app/services/google_sheet_service.py` & `docs/google_apps_script_zalo_oa.gs`):**
  - Đã triển khai Google Apps Script Web App và **test thực tế trả `HTTP 200` (`{"ok":true,"action":"appended"}`)**.
  - Tự tạo tab **`Khach_Zalo_OA`** (tiêu đề xanh ngọc), tự gom/cập nhật theo `Zalo User ID` (không trùng dòng khi khách vừa bấm Quan tâm rồi bấm Chia sẻ SĐT).
- **Poster A5 bản in chính thức (`docs/Poster_QR_Zalo_OA_A5.pdf` & `scripts/generate_a5_poster_pdf.py`):**
  - Bản in màu chuẩn khổ **A5 (`148 × 210 mm`, 1 trang)** mang đúng thông tin chính thức: **Phòng khám đa khoa Trường ĐHYK PNT**, **461 Sư Vạn Hạnh, Phường Hòa Hưng, TP. Hồ Chí Minh**, Hotline **`028 3862 0120`**, `OA ID: 251005438065116569`.
  - *(Ghi chú: Poster này vẫn có thể dùng ngay hôm nay để khách quét bấm Quan tâm OA; chỉ lưu ý Bước 2 tự bật thẻ Chia sẻ SĐT sẽ chạy sau khi nâng gói OA và kích hoạt Token).*

### 1.4. Các tính năng nền tảng khác đã có sẵn trong Gateway
- Gửi trực tiếp Zalo OA API v3.0 (`0đ`) & Gửi ZNS theo mẫu (có kiểm soát ngân sách 100% VNĐ & chống gửi trùng `idempotency_key`).
- Import danh sách bệnh nhân Excel/CSV & đồng bộ đối chiếu HIS 3 tầng.
- Chatbot CSKH Y tế dùng **AI Local Tầng 1 (`0đ`, tuyệt đối không dùng Cloud AI cho dữ liệu y tế)** + Hộp thư Handover / Cảnh báo đánh giá thấp 1–3 sao.
- Chuẩn ngày giờ Việt Nam `dd/mm/yyyy, hh:mm:ss` (GMT+7) & Lịch chọn ngày Thứ 2 đầu tuần (`T2 → CN`).

---

## 2. Quy trình 5 phút để KÍCH HOẠT NGAY khi nâng cấp gói Zalo OA

Ngay khi phòng khám nâng gói Zalo OA (gói **Dùng thử / Nâng cao / Premium** tại `https://oa.zalo.me` → **Quản lý tài khoản → Quản lý gói & DV**, hoặc quyết định thay thế `Fchat Chatbot` tại **Quản lý liên kết**):

1. **Lấy `OA Access Token` & `Refresh Token`:**
   - Mở `https://developers.zalo.me/tools/explorer/298274064187995171`.
   - Đổi **Loại access token** → **`OA Access Token`** (Version 4, App `PKDKPNTWebappOA`) → bấm **Lấy Access Token** → chọn OA `251005438065116569` → bấm **Cho phép**.
   - Copy chuỗi **`Refresh token`**.
2. **Hoàn tất Webhook trên Zalo Developers (`https://developers.zalo.me/app/298274064187995171/webhook`):**
   - Đảm bảo đã lưu `https://zalooapkdkpnt.vercel.app/api/zalo/webhook`.
   - Copy **OA Secret Key**.
   - Bật công tắc cho các sự kiện: **`follow`**, **`user_submit_info`**, **`user_send_text`**, **`user_feedback`**.
3. **Cập nhật biến môi trường trên Vercel (`Settings → Environment Variables`) & Redeploy:**
   - Gắn **Neon Postgres** (miễn phí trong tab **Storage** của Vercel) → đảm bảo có biến `DATABASE_URL` để lưu bền vững `OATokenState` (Token tự làm mới không bị mất khi serverless ngủ đông).
   - Điền/kiểm tra đủ:
     - `ZALO_MODE=production`
     - `ZALO_WEBHOOK_SECRET` = *(OA Secret Key vừa copy)*
     - `ZALO_INITIAL_REFRESH_TOKEN` = *(Refresh token vừa copy)*
     - `ZALO_OA_NAME=Phòng khám đa khoa Trường ĐHYK PNT`
     - `ZALO_FACILITY_NAME=Phòng khám đa khoa Trường ĐHYK PNT`
     - `ZALO_HOTLINE=028 3862 0120`
     - `GOOGLE_SHEET_WEBHOOK_URL` = *(URL Apps Script Web App đã tạo)*
   - Bấm **Redeploy**.
4. **Nạp Token & Test thực tế trên điện thoại:**
   - Mở `https://zalooapkdkpnt.vercel.app/` → đăng nhập `admin` → tab **📱 QR Quầy, Tag & OA** → bấm **🔄 Làm mới Token ngay**.
   - Trên điện thoại: **Bỏ quan tâm** OA → quét lại [Poster_QR_Zalo_OA_A5.pdf](Poster_QR_Zalo_OA_A5.pdf) → bấm **Quan tâm** → bấm **Chia sẻ** trên thẻ thông tin → kiểm tra dòng SĐT xuất hiện trong tab `Khach_Zalo_OA` trên Google Sheet.

---

## 3. Lộ trình triển khai tiếp theo SAU KHI nâng cấp gói Zalo OA

1. **Kiểm thử IP Việt Nam cho Webhook (nếu cần):**
   - Nếu khi chạy thực tế trên Vercel (`IP US`) mà Zalo hạn chế trường dữ liệu nhạy cảm (SĐT trong `user_submit_info`), chuyển điểm nhận Webhook sang server/reverse-proxy có **IP Việt Nam** (ví dụ hạ tầng nội viện) — toàn bộ mã nguồn FastAPI giữ nguyên 100%.
2. **Tự động làm mới Token OA định kỳ (Cron Job):**
   - Bật lịch chạy định kỳ (GitHub Actions Cron hoặc Vercel Cron mỗi 12–18 giờ) gọi làm mới `access_token` OAuth v4 trước khi hết hạn 25 giờ để không bao giờ gián đoạn gửi tin.
3. **Kích hoạt Gửi tin nhắn trực tiếp OA (`0đ`) & ZNS tích hợp HIS:**
   - Đăng ký & duyệt 3 mẫu ZNS trên ZCA (`ZNS_TEMPLATE_APPOINTMENT`, `ZNS_TEMPLATE_RESULT`, `ZNS_TEMPLATE_RATING`) theo checklist tại `docs/zalo_oa_zns_templates_checklist.md`.
   - Nối API nội bộ HIS gọi `POST /api/his/oa/send` (ưu tiên kênh OA `0đ` cho bệnh nhân đã quét QR chia sẻ SĐT, chỉ fallback ZNS khi chưa quan tâm OA).
4. **Cấu hình Menu tương tác OA & Nhãn phân nhóm bệnh nhân:**
   - Sau khi gói OA mở khóa *Thiết lập menu* và *Quản lý nhãn*, thiết lập thanh Menu nhanh trong khung chat (Đặt lịch khám, Tra cứu kết quả, Hướng dẫn BHYT, Gặp CSKH) và tự động gắn nhãn nhóm bệnh nhân (Khám định kỳ, KSK, Mãn tính, VIP).
5. **Xoay vòng khóa bảo mật (`App Secret`):**
   - Tạo lại `App Secret` mới trên `developers.zalo.me` và cập nhật lên Vercel + `.env.local` trước khi vận hành chính thức diện rộng.
