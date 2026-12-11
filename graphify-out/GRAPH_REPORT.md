# Graph Report - Zalo OA  (2026-12-11)

## Corpus Check
- 41 files · ~45,753 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 4 file(s) not represented in the graph (top: .example 1, (none) 1, .gs 1)

## Summary
- 603 nodes · 1827 edges · 20 communities (16 shown, 4 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 116 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `f7b1e281`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- app.js
- mapping_service.py
- User
- vercel.json
- User
- time_utils.py
- schemas.py
- chatbot_service.py
- test_gateway.py
- config.py
- oa_direct_service.py
- Phần 2: Checklist Cấu Hình Zalo Developers & Zalo Cloud (ZCA)
- auth.py
- ai_local.py
- 1. Những gì ĐÃ triển khai & xác minh hoạt động
- Zalo OA Gateway — Y tế & Dược phẩm
- zalo_oa_gateway_rules.md

## God Nodes (most connected - your core abstractions)
1. `User` - 58 edges
2. `now_vn_naive()` - 46 edges
3. `format_vn_datetime()` - 40 edges
4. `apiRequest()` - 23 edges
5. `post()` - 22 edges
6. `send_direct_oa_message()` - 21 edges
7. `get()` - 21 edges
8. `send_zns_message()` - 21 edges
9. `OATokenState` - 20 edges
10. `escapeHtml()` - 20 edges

## Surprising Connections (you probably didn't know these)
- `2. Quy trình 5 phút để KÍCH HOẠT NGAY khi nâng cấp gói Zalo OA` --references--> `OATokenState`  [INFERRED]
  docs/PROJECT_HANDOFF_PAUSED.md → app/models.py
- `serve_index()` --references--> `get()`  [EXTRACTED]
  app/main.py → tests/test_gateway.py
- `zalo_webhook_health_ping()` --references--> `get()`  [EXTRACTED]
  app/routers/webhook_router.py → tests/test_gateway.py
- `build_poster_html()` --calls--> `render_qr_bytes()`  [EXTRACTED]
  scripts/generate_a5_poster_pdf.py → app/services/qr_service.py
- `generate_a5_poster_pdf()` --calls--> `get_qr_follow_config()`  [EXTRACTED]
  scripts/generate_a5_poster_pdf.py → app/services/qr_service.py

## Import Cycles
- 2-file cycle: `app/database.py -> app/models.py -> app/database.py`

## Communities (20 total, 4 thin omitted)

### Community 0 - "app.js"
Cohesion: 0.11
Nodes (69): apiRequest(), appendChatMessage(), applyRoleGating(), bindAuthEvents(), bindChatbotEvents(), bindDatePickerEvents(), bindHandoverEvents(), bindNavEvents() (+61 more)

### Community 1 - "mapping_service.py"
Cohesion: 0.08
Nodes (30): AppSetting, HISPatientRecord, OAFollowerCandidate, build_his_patients_template_xlsx(), confirm_candidate_mapping(), _extract_vn_phone(), _get_current_oa_access_token(), get_mapping_summary() (+22 more)

### Community 2 - "User"
Cohesion: 0.06
Nodes (21): Base, get_db(), init_db(), lifespan(), _seed_initial_data(), serve_index(), FAQItem, OATokenState (+13 more)

### Community 3 - "vercel.json"
Cohesion: 0.50
Nodes (3): builds, routes, $schema

### Community 4 - "User"
Cohesion: 0.13
Nodes (20): require_admin(), health_check(), CustomerTag, User, download_his_patients_template(), create_tag(), dashboard_summary(), delete_tag() (+12 more)

### Community 5 - "time_utils.py"
Cohesion: 0.08
Nodes (27): ZNSLog, dashboard_send_zns(), download_template_xlsx(), his_send_zns(), import_zns_file(), list_zns_logs(), ZNSImportResponse, ZNSLogsResponse (+19 more)

### Community 6 - "schemas.py"
Cohesion: 0.11
Nodes (32): confirm_candidate(), dashboard_sync_his_patients(), his_sync_patients(), ignore_follower_candidate(), import_his_patients(), list_follower_candidates(), list_his_patients(), mapping_summary() (+24 more)

### Community 7 - "chatbot_service.py"
Cohesion: 0.11
Nodes (16): HandoverTicket, list_handover_tickets(), reply_handover_ticket(), resolve_handover_ticket(), simulate_chatbot(), zalo_webhook(), zalo_webhook_health_ping(), _append_ticket_message() (+8 more)

### Community 8 - "test_gateway.py"
Cohesion: 0.05
Nodes (10): _sign_webhook_body(), TestAuthAndRBAC, TestFollowerSyncAndHISAutoMapping, TestHandoverFAQTagsAndOA, TestHealthAndStatic, TestHISZNSIdempotencyAndBudget, TestOADirectV3, TestProductionPreflightAntiSilentMock (+2 more)

### Community 9 - "config.py"
Cohesion: 0.10
Nodes (10): _get_bool(), _get_env(), _get_float(), _get_int(), _parse_env_file(), reload_settings(), Settings, build_poster_html() (+2 more)

### Community 10 - "oa_direct_service.py"
Cohesion: 0.10
Nodes (23): OAMessageLog, PatientOALink, create_or_update_patient_oa_link(), delete_patient_oa_link(), list_oa_direct_logs(), list_patient_oa_links(), PatientOALinkCreate, PatientOALinkOut (+15 more)

### Community 11 - "Phần 2: Checklist Cấu Hình Zalo Developers & Zalo Cloud (ZCA)"
Cohesion: 0.15
Nodes (12): Bước 1: Tạo & liên kết Ứng dụng trên Zalo Developers, Bước 2: Xin cấp quyền (Permissions) cho OA API v3.0, Bước 3: Thiết lập Zalo Cloud Account (ZCA) & Nộp duyệt 3 mẫu ZNS, Bước 4: Cấu hình Webhook nhận sự kiện (HTTPS), Bước 5: Quy ước bảo mật biến môi trường (`.env.local` ngoài Git), Bước 6: Kiểm thử Sandbox / Development Mode trước khi Go-Live, Bộ Mẫu Template ZNS Chuẩn Ngành Y Tế & Checklist Cấu Hình Zalo Developers, Mẫu 1: Xác nhận / Nhắc lịch khám & tái khám (+4 more)

### Community 12 - "auth.py"
Cohesion: 0.11
Nodes (15): _b64url_decode(), _b64url_encode(), create_access_token(), decode_access_token(), get_current_user(), hash_password(), verify_his_api_key(), verify_password() (+7 more)

### Community 13 - "ai_local.py"
Cohesion: 0.22
Nodes (7): _call_gemma_local(), _call_ollama_local(), _call_qwen_local(), check_ai_local_health(), generate_local_medical_reply(), _probe_endpoint(), static_medical_fallback_reply()

### Community 14 - "1. Những gì ĐÃ triển khai & xác minh hoạt động"
Cohesion: 0.22
Nodes (8): 1.1. Hạ tầng Mã nguồn, GitHub & Vercel Production, 1.2. Kết nối Zalo Developers (`PKDKPNTWebappOA` — App ID `298274064187995171`), 1.3. Luồng Quét QR → Quan tâm → Chia sẻ SĐT Zalo mặc định & Đồng bộ Google Sheet, 1.4. Các tính năng nền tảng khác đã có sẵn trong Gateway, 1. Những gì ĐÃ triển khai & xác minh hoạt động, 2. Quy trình 5 phút để KÍCH HOẠT NGAY khi nâng cấp gói Zalo OA, 3. Lộ trình triển khai tiếp theo SAU KHI nâng cấp gói Zalo OA, Ghi chú Bàn giao & Tạm dừng Dự án — Zalo OA Gateway (PKĐK Trường ĐHYK PNT)

### Community 16 - "Zalo OA Gateway — Y tế & Dược phẩm"
Cohesion: 0.33
Nodes (5): 1. Tính năng cốt lõi, 2. Cài đặt & Khởi chạy nhanh, 3. Ví dụ gọi API từ HIS/EMR, 4. Chuyển sang chế độ Production, Zalo OA Gateway — Y tế & Dược phẩm

## Knowledge Gaps
- **4 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `User`, `time_utils.py`, `schemas.py`, `chatbot_service.py`, `oa_direct_service.py`, `auth.py`?**
  _High betweenness centrality (0.063) - this node is a cross-community bridge._
- **Are the 43 inferred relationships involving `User` (e.g. with `create_access_token()` and `get_current_user()`) actually correct?**
  _`User` has 43 INFERRED edges - model-reasoned connections that need verification._
- **Should `app.js` be split into smaller, more focused modules?**
  _Cohesion score 0.105175983436853 - nodes in this community are weakly interconnected._
- **Why does `now_vn_naive()` connect `mapping_service.py` to `User`, `User`, `time_utils.py`, `chatbot_service.py`, `oa_direct_service.py`?**
  _High betweenness centrality (0.048) - this node is a cross-community bridge._
- **Should `mapping_service.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07539682539682539 - nodes in this community are weakly interconnected._
- **Why does `format_vn_datetime()` connect `chatbot_service.py` to `mapping_service.py`, `User`, `User`, `time_utils.py`, `schemas.py`, `oa_direct_service.py`?**
  _High betweenness centrality (0.035) - this node is a cross-community bridge._
- **Should `User` be split into smaller, more focused modules?**
  _Cohesion score 0.05827505827505827 - nodes in this community are weakly interconnected._