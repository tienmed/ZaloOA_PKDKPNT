# Bộ Mẫu Template ZNS Chuẩn Ngành Y Tế & Checklist Cấu Hình Zalo Developers

- **Zalo OA ID:** `251005438065116569` (`https://zalo.me/251005438065116569`)
- **Danh mục:** Y tế & Dược phẩm (Tài khoản Xác thực)
- **Mục tiêu:** Sẵn sàng nộp duyệt trên **Zalo Cloud Account (ZCA)** và cấu hình kết nối **Zalo OA API v3.0 + ZNS** với hệ thống HIS/EMR nội bộ.

> [!IMPORTANT]
> **Nguyên tắc duyệt ZNS ngành Y tế & Bảo mật dữ liệu người bệnh:**
> 1. **Tuyệt đối không đưa chẩn đoán bệnh, tên bệnh nhạy cảm, hay chỉ số xét nghiệm chi tiết** vào nội dung ZNS (dễ bị Zalo từ chối vì chính sách dữ liệu y tế nhạy cảm và rủi ro lộ thông tin khi người khác cầm máy).
> 2. **Không chèn ngôn từ quảng cáo/khuyến mãi** trong mẫu ZNS giao dịch (Transaction) hoặc hậu mãi (CSKH) — nếu có sẽ bị từ chối hoặc bị áp mức cước cao hơn.
> 3. Mọi mốc ngày giờ truyền vào ZNS phải chuẩn hóa theo giờ Việt Nam (GMT+7): `dd/mm/yyyy, hh:mm` (24h).

---

## Phần 1: Bộ 3 Mẫu Template ZNS Nộp Duyệt (ZCA)

### Mẫu 1: Xác nhận / Nhắc lịch khám & tái khám
- **Loại mẫu ZNS:** Dạng Bảng (Table) — Mục đích: **Giao dịch (Transaction)** *(Tag: Xác nhận / Nhắc hẹn)*.
- **Thời điểm bắn từ HIS:** Ngay khi đặt lịch thành công, và/hoặc nhắc tự động trước giờ hẹn 24 giờ.

**Nội dung hiển thị:**
> **THÔNG BÁO LỊCH KHÁM**
>
> Kính chào Quý khách **\<customer_name\>**,
> **\<facility_name\>** trân trọng thông báo thông tin lịch khám của Quý khách như sau:
>
> | Trường thông tin | Tham số (`template_data`) | Ví dụ hợp lệ |
> | :--- | :--- | :--- |
> | Mã lịch hẹn | `<appointment_code>` | `LK-20261215-042` |
> | Thời gian khám | `<appointment_time>` | `15/12/2026, 08:30` |
> | Chuyên khoa / Phòng | `<department>` | `Phòng khám Nội tổng quát - Tầng 2` |
> | Địa điểm | `<location>` | `<Địa chỉ cơ sở khám>` |
> | Ghi chú chuẩn bị | `<note>` | `Mang theo CCCD/BHYT, nhịn ăn sáng trước XN` |
>
> Quý khách vui lòng đến trước 15 phút để làm thủ tục tiếp đón. Nếu cần thay đổi lịch hẹn, vui lòng chọn nút bên dưới.
>
> **Nút CTA (Call-to-Action):**
> - Nút 1 (Liên kết): `Xem hướng dẫn / Đổi lịch` → `https://<domain_noi_vien>/lich-hen?code=<appointment_code>`
> - Nút 2 (Gọi điện): `Gọi tổng đài CSKH` → `<so_hotline>`

**Bảng khai báo tham số khi nộp duyệt trên ZCA:**

| Tên tham số | Kiểu dữ liệu ZCA | Độ dài tối đa gợi ý | Bắt buộc |
| :--- | :--- | :---: | :---: |
| `customer_name` | `STRING` | 30 ký tự | Có |
| `facility_name` | `STRING` | 50 ký tự | Có |
| `appointment_code` | `STRING` | 30 ký tự | Có |
| `appointment_time` | `STRING` | 30 ký tự | Có |
| `department` | `STRING` | 50 ký tự | Có |
| `location` | `STRING` | 80 ký tự | Có |
| `note` | `STRING` | 100 ký tự | Không |

---

### Mẫu 2: Thông báo đã có kết quả cận lâm sàng / Khám sức khỏe (KSK)
- **Loại mẫu ZNS:** Dạng Bảng (Table) — Mục đích: **Giao dịch (Transaction)**.
- **Thời điểm bắn từ HIS/LIS:** Khi trạng thái phiếu xét nghiệm / chẩn đoán hình ảnh / hồ sơ KSK chuyển sang `DA_DUYET_KET_QUA`.

**Nội dung hiển thị:**
> **THÔNG BÁO CÓ KẾT QUẢ KHÁM**
>
> Kính chào Quý khách **\<customer_name\>**,
> Kết quả dịch vụ y tế của Quý khách tại **\<facility_name\>** đã sẵn sàng.
>
> | Trường thông tin | Tham số (`template_data`) | Ví dụ hợp lệ |
> | :--- | :--- | :--- |
> | Mã hồ sơ / Mã tra cứu | `<record_code>` | `HS-20261215-0189` |
> | Loại dịch vụ | `<service_type>` | `Xét nghiệm & Khám sức khỏe định kỳ` |
> | Ngày thực hiện | `<exam_date>` | `15/12/2026` |
> | Trạng thái | `<status>` | `Đã có kết quả` |
>
> Vì bảo mật thông tin sức khỏe cá nhân, Quý khách vui lòng nhấn nút bên dưới và xác thực để xem hoặc tải bản điện tử.
>
> **Nút CTA (Call-to-Action):**
> - Nút 1 (Liên kết): `Tra cứu kết quả bảo mật` → `https://<domain_noi_vien>/tra-cuu?code=<record_code>`
> - Nút 2 (Chat OA): `Nhắn tin tư vấn` → `https://zalo.me/251005438065116569`

**Bảng khai báo tham số khi nộp duyệt trên ZCA:**

| Tên tham số | Kiểu dữ liệu ZCA | Độ dài tối đa gợi ý | Bắt buộc |
| :--- | :--- | :---: | :---: |
| `customer_name` | `STRING` | 30 ký tự | Có |
| `facility_name` | `STRING` | 50 ký tự | Có |
| `record_code` | `STRING` | 30 ký tự | Có |
| `service_type` | `STRING` | 60 ký tự | Có |
| `exam_date` | `STRING` | 20 ký tự | Có |
| `status` | `STRING` | 30 ký tự | Có |

> [!TIP]
> Nếu đơn vị chưa có cổng web tra cứu kết quả online, có thể thay Nút 1 bằng hướng dẫn nhận kết quả trực tiếp tại quầy hoặc hẹn bác sĩ gọi tư vấn, và để Nút 2 trỏ về khung chat OA để nhân viên CSKH hỗ trợ.

---

### Mẫu 3: Khảo sát mức độ hài lòng sau khám (ZNS Rating)
- **Loại mẫu ZNS:** **Đánh giá dịch vụ (ZNS Rating — 1 đến 5 sao)** — Mục đích: **Chăm sóc khách hàng / Hậu mãi**.
- **Thời điểm bắn từ HIS:** Tự động gửi sau khi đóng hồ sơ khám/thanh toán **2 – 4 giờ** (chỉ gửi trong khung giờ hành chính `08:00 – 20:00`, tránh làm phiền ban đêm).

**Nội dung hiển thị:**
> **ĐÁNH GIÁ CHẤT LƯỢNG DỊCH VỤ**
>
> Kính chào Quý khách **\<customer_name\>**,
> Cảm ơn Quý khách đã tin tưởng sử dụng dịch vụ tại **\<facility_name\>** vào ngày **\<exam_date\>** (Mã hồ sơ: **\<record_code\>**).
>
> Quý khách vui lòng dành vài giây đánh giá mức độ hài lòng để chúng tôi phục vụ ngày càng tốt hơn. Mọi ý kiến đóng góp đều được ghi nhận và bảo mật.
>
> *(Hệ thống ZNS Rating tự động hiển thị thanh chọn 1–5 sao + danh sách tiêu chí góp ý nhanh: Quy trình tiếp đón, Thời gian chờ, Thái độ nhân viên, Tư vấn chuyên môn, Cơ sở vật chất)*

> [!NOTE]
> **Xử lý tự động theo điểm đánh giá (Webhook ZNS Feedback):**
> - Đánh giá **1–3 sao** → Gateway tự động gửi cảnh báo ngay tới nhóm/nhân viên Quản lý chất lượng (QLCL) nội bộ + gắn Tag `CAN_CHAM_SOC_KHAN` để gọi điện hỏi thăm trong vòng 2 giờ.
> - Đánh giá **4–5 sao** → Tự động gửi lời cảm ơn + ghi nhận chỉ số hài lòng vào báo cáo tuần.

---

## Phần 2: Checklist Cấu Hình Zalo Developers & Zalo Cloud (ZCA)

Thực hiện theo đúng thứ tự 6 bước dưới đây để sẵn sàng tích hợp với HIS/EMR:

### Bước 1: Tạo & liên kết Ứng dụng trên Zalo Developers
- [ ] Đăng nhập [developers.zalo.me](https://developers.zalo.me) bằng tài khoản Quản trị viên (Admin) của OA.
- [ ] Tạo 1 Ứng dụng mới (ví dụ: `HIS-ZaloOA-Gateway`) và lưu lại **`App ID`** + **`App Secret`**.
- [ ] Vào mục **Official Account → Quản lý Official Account** → Liên kết ứng dụng với OA ID `251005438065116569`.

### Bước 2: Xin cấp quyền (Permissions) cho OA API v3.0
- [ ] Trong mục **Official Account → Thiết lập quyền**, bật và gửi xét duyệt các quyền tối thiểu:
  - Quyền gửi tin nhắn văn bản / ảnh / đính kèm / tin Tư vấn.
  - Quyền quản lý thông tin người dùng & gắn Tag (`OA Tagging`).
  - Quyền nhận sự kiện người dùng tương tác (Webhook).
- [ ] Cấu hình **Callback URL** (cho luồng OAuth v4 lấy `authorization_code` lần đầu) trỏ về endpoint HTTPS của đơn vị.

### Bước 3: Thiết lập Zalo Cloud Account (ZCA) & Nộp duyệt 3 mẫu ZNS
- [ ] Đăng nhập [account.zalo.cloud](https://account.zalo.cloud) và liên kết với OA `251005438065116569` + App ID ở Bước 1.
- [ ] Nạp ngân sách dự phòng vào tài khoản ZCA bằng **VNĐ** (gợi ý khởi đầu `500.000 đ – 1.000.000 đ` để chạy thử nghiệm và vận hành giai đoạn đầu; cước ZNS giao dịch thường khoảng ~200đ – 330đ/tin tùy loại mẫu theo biểu phí Zalo Cloud hiện hành).
- [ ] Tạo và gửi duyệt **3 mẫu Template ZNS** ở Phần 1 → Ghi lại 3 mã **`template_id`** sau khi Zalo duyệt (thường mất 1–3 ngày làm việc).

### Bước 4: Cấu hình Webhook nhận sự kiện (HTTPS)
- [ ] Chuẩn bị 1 endpoint HTTPS có chứng chỉ SSL hợp lệ, ví dụ: `https://<domain_noi_vien>/api/zalo/webhook`.
- [ ] Vào **Zalo Developers → Webhook**, dán URL, lấy **`OA Secret Key`** (dùng để xác thực chữ ký `X-ZEvent-Signature` trên mọi request từ Zalo gửi về).
- [ ] Bật tối thiểu các sự kiện Webhook sau:
  - `user_send_text`, `user_send_image`, `user_send_file` (bệnh nhân nhắn tin CSKH)
  - `follow`, `unfollow` (người bệnh quan tâm / bỏ quan tâm)
  - `user_received_message`, `user_feedback` (trạng thái nhận ZNS & kết quả đánh giá sao)

### Bước 5: Quy ước bảo mật biến môi trường (`.env.local` ngoài Git)
Khi triển khai mã nguồn `Zalo OA Gateway`, toàn bộ khóa bí mật chỉ lưu trong tệp `.env.local` tại gốc dự án (đã chặn bởi `.gitignore`):

```dotenv
# Zalo OA & ZNS Credentials (KHÔNG commit lên Git)
ZALO_OA_ID=251005438065116569
ZALO_APP_ID=<app_id_tu_zalo_developers>
ZALO_APP_SECRET=<app_secret_tu_zalo_developers>
ZALO_WEBHOOK_SECRET=<oa_secret_key_de_verify_signature>

# Token khởi tạo ban đầu (Gateway sẽ tự động refresh & lưu vào DB mã hóa)
ZALO_INITIAL_REFRESH_TOKEN=<refresh_token_lan_dau>

# Template ID sau khi ZCA duyệt
ZNS_TEMPLATE_APPOINTMENT=<template_id_mau_1>
ZNS_TEMPLATE_RESULT=<template_id_mau_2>
ZNS_TEMPLATE_RATING=<template_id_mau_3>

# Kết nối HIS/EMR & AI Local Tầng 1 (0đ)
HIS_API_BASE_URL=https://<his_noi_vien>/api
AI_LOCAL_ENDPOINT=https://pnt.badt.vn/qwen/v1
```

### Bước 6: Kiểm thử Sandbox / Development Mode trước khi Go-Live
- [ ] Dùng tham số `"mode": "development"` khi gọi API gửi ZNS cho danh sách SĐT nội bộ (Admin OA) để kiểm tra hiển thị miễn phí (`0đ`).
- [ ] Xác minh tự động làm mới `access_token` hoạt động ổn định trước khi chuyển sang chế độ Production.
