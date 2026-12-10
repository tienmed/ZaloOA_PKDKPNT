# Graph Report - Zalo OA  (2026-12-10)

## Corpus Check
- 40 files · ~44,270 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 4 file(s) not represented in the graph (top: .example 1, (none) 1, .gs 1)

## Summary
- 591 nodes · 1813 edges · 17 communities (13 shown, 4 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 118 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `18ad988e`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- app.js
- mapping_service.py
- User
- vercel.json
- time_utils.py
- schemas.py
- chatbot_service.py
- test_gateway.py
- config.py
- oa_router.py
- Phần 2: Checklist Cấu Hình Zalo Developers & Zalo Cloud (ZCA)
- conftest.py
- Zalo OA Gateway — Y tế & Dược phẩm
- zalo_oa_gateway_rules.md

## God Nodes (most connected - your core abstractions)
1. `User` - 58 edges
2. `now_vn_naive()` - 45 edges
3. `format_vn_datetime()` - 39 edges
4. `post()` - 24 edges
5. `apiRequest()` - 23 edges
6. `send_direct_oa_message()` - 21 edges
7. `send_zns_message()` - 21 edges
8. `get()` - 20 edges
9. `OATokenState` - 20 edges
10. `escapeHtml()` - 20 edges

## Surprising Connections (you probably didn't know these)
- `build_poster_html()` --calls--> `render_qr_bytes()`  [EXTRACTED]
  scripts/generate_a5_poster_pdf.py → app/services/qr_service.py
- `generate_a5_poster_pdf()` --calls--> `get_qr_follow_config()`  [EXTRACTED]
  scripts/generate_a5_poster_pdf.py → app/services/qr_service.py
- `login()` --references--> `post()`  [EXTRACTED]
  app/routers/auth_router.py → tests/test_gateway.py
- `logout()` --references--> `post()`  [EXTRACTED]
  app/routers/auth_router.py → tests/test_gateway.py
- `create_faq()` --references--> `post()`  [EXTRACTED]
  app/routers/faq_router.py → tests/test_gateway.py

## Import Cycles
- 2-file cycle: `app/database.py -> app/models.py -> app/database.py`

## Communities (17 total, 4 thin omitted)

### Community 0 - "app.js"
Cohesion: 0.11
Nodes (69): apiRequest(), appendChatMessage(), applyRoleGating(), bindAuthEvents(), bindChatbotEvents(), bindDatePickerEvents(), bindHandoverEvents(), bindNavEvents() (+61 more)

### Community 1 - "mapping_service.py"
Cohesion: 0.08
Nodes (37): HISPatientRecord, OAFollowerCandidate, confirm_candidate(), dashboard_sync_his_patients(), download_his_patients_template(), his_sync_patients(), ignore_follower_candidate(), import_his_patients() (+29 more)

### Community 2 - "User"
Cohesion: 0.05
Nodes (28): _b64url_decode(), _b64url_encode(), create_access_token(), decode_access_token(), get_current_user(), hash_password(), require_admin(), verify_his_api_key() (+20 more)

### Community 3 - "vercel.json"
Cohesion: 0.50
Nodes (3): builds, routes, $schema

### Community 5 - "time_utils.py"
Cohesion: 0.07
Nodes (27): ZNSLog, dashboard_send_zns(), download_template_xlsx(), his_send_zns(), import_zns_file(), list_zns_logs(), ZNSImportResponse, ZNSLogsResponse (+19 more)

### Community 6 - "schemas.py"
Cohesion: 0.11
Nodes (29): PatientOALink, create_or_update_patient_oa_link(), dashboard_send_oa_direct(), delete_patient_oa_link(), his_send_oa_direct(), list_oa_direct_logs(), list_patient_oa_links(), CandidateConfirmRequest (+21 more)

### Community 7 - "chatbot_service.py"
Cohesion: 0.11
Nodes (17): HandoverTicket, list_handover_tickets(), reply_handover_ticket(), resolve_handover_ticket(), simulate_chatbot(), _call_gemma_local(), _call_ollama_local(), _call_qwen_local() (+9 more)

### Community 8 - "test_gateway.py"
Cohesion: 0.05
Nodes (10): _sign_webhook_body(), TestAuthAndRBAC, TestFollowerSyncAndHISAutoMapping, TestHandoverFAQTagsAndOA, TestHealthAndStatic, TestHISZNSIdempotencyAndBudget, TestOADirectV3, TestProductionPreflightAntiSilentMock (+2 more)

### Community 9 - "config.py"
Cohesion: 0.10
Nodes (10): _get_bool(), _get_env(), _get_float(), _get_int(), _parse_env_file(), reload_settings(), Settings, build_poster_html() (+2 more)

### Community 10 - "oa_router.py"
Cohesion: 0.05
Nodes (47): health_check(), serve_index(), AppSetting, CustomerTag, OAMessageLog, OATokenState, create_tag(), dashboard_summary() (+39 more)

### Community 11 - "Phần 2: Checklist Cấu Hình Zalo Developers & Zalo Cloud (ZCA)"
Cohesion: 0.15
Nodes (12): Bước 1: Tạo & liên kết Ứng dụng trên Zalo Developers, Bước 2: Xin cấp quyền (Permissions) cho OA API v3.0, Bước 3: Thiết lập Zalo Cloud Account (ZCA) & Nộp duyệt 3 mẫu ZNS, Bước 4: Cấu hình Webhook nhận sự kiện (HTTPS), Bước 5: Quy ước bảo mật biến môi trường (`.env.local` ngoài Git), Bước 6: Kiểm thử Sandbox / Development Mode trước khi Go-Live, Bộ Mẫu Template ZNS Chuẩn Ngành Y Tế & Checklist Cấu Hình Zalo Developers, Mẫu 1: Xác nhận / Nhắc lịch khám & tái khám (+4 more)

### Community 12 - "conftest.py"
Cohesion: 0.21
Nodes (5): admin_headers(), client(), cskh_headers(), his_headers(), _login_and_get_headers()

### Community 16 - "Zalo OA Gateway — Y tế & Dược phẩm"
Cohesion: 0.33
Nodes (5): 1. Tính năng cốt lõi, 2. Cài đặt & Khởi chạy nhanh, 3. Ví dụ gọi API từ HIS/EMR, 4. Chuyển sang chế độ Production, Zalo OA Gateway — Y tế & Dược phẩm

## Knowledge Gaps
- **4 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `User` connect `User` to `mapping_service.py`, `time_utils.py`, `schemas.py`, `chatbot_service.py`, `oa_router.py`?**
  _High betweenness centrality (0.063) - this node is a cross-community bridge._
- **Are the 44 inferred relationships involving `User` (e.g. with `create_access_token()` and `get_current_user()`) actually correct?**
  _`User` has 44 INFERRED edges - model-reasoned connections that need verification._
- **Should `app.js` be split into smaller, more focused modules?**
  _Cohesion score 0.105175983436853 - nodes in this community are weakly interconnected._
- **Why does `now_vn_naive()` connect `oa_router.py` to `mapping_service.py`, `User`, `time_utils.py`, `chatbot_service.py`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._
- **Should `mapping_service.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08125 - nodes in this community are weakly interconnected._
- **Why does `format_vn_datetime()` connect `oa_router.py` to `mapping_service.py`, `User`, `time_utils.py`, `schemas.py`, `chatbot_service.py`?**
  _High betweenness centrality (0.034) - this node is a cross-community bridge._
- **Should `User` be split into smaller, more focused modules?**
  _Cohesion score 0.05389942788316772 - nodes in this community are weakly interconnected._