# Graph Report - Zalo OA  (2026-12-10)

## Corpus Check
- 37 files · ~43,768 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 3 file(s) not represented in the graph (top: .example 1, (none) 1, .vbs 1)

## Summary
- 575 nodes · 1782 edges · 18 communities (14 shown, 4 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 123 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- app.js
- mapping_service.py
- now_vn_naive
- oa_direct_service.py
- User
- time_utils.py
- mapping_router.py
- ai_local.py
- test_gateway.py
- config.py
- qr_service.py
- Phần 2: Checklist Cấu Hình Zalo Developers & Zalo Cloud (ZCA)
- conftest.py
- Zalo OA Gateway — Y tế & Dược phẩm
- zalo_oa_gateway_rules.md

## God Nodes (most connected - your core abstractions)
1. `User` - 58 edges
2. `now_vn_naive()` - 43 edges
3. `format_vn_datetime()` - 37 edges
4. `post()` - 24 edges
5. `apiRequest()` - 23 edges
6. `send_zns_message()` - 21 edges
7. `send_direct_oa_message()` - 21 edges
8. `OATokenState` - 20 edges
9. `escapeHtml()` - 20 edges
10. `get()` - 20 edges

## Surprising Connections (you probably didn't know these)
- `simulate_chatbot()` --references--> `post()`  [EXTRACTED]
  app/routers/webhook_router.py → tests/test_gateway.py
- `login()` --references--> `post()`  [EXTRACTED]
  app/routers/auth_router.py → tests/test_gateway.py
- `mapping_summary()` --references--> `get()`  [EXTRACTED]
  app/routers/mapping_router.py → tests/test_gateway.py
- `dashboard_send_oa_direct()` --references--> `post()`  [EXTRACTED]
  app/routers/oa_direct_router.py → tests/test_gateway.py
- `his_send_oa_direct()` --references--> `post()`  [EXTRACTED]
  app/routers/oa_direct_router.py → tests/test_gateway.py

## Import Cycles
- 2-file cycle: `app/database.py -> app/models.py -> app/database.py`

## Communities (18 total, 4 thin omitted)

### Community 0 - "app.js"
Cohesion: 0.11
Nodes (69): apiRequest(), appendChatMessage(), applyRoleGating(), bindAuthEvents(), bindChatbotEvents(), bindDatePickerEvents(), bindHandoverEvents(), bindNavEvents() (+61 more)

### Community 1 - "mapping_service.py"
Cohesion: 0.08
Nodes (36): _seed_initial_data(), HISPatientRecord, OAFollowerCandidate, confirm_candidate(), dashboard_sync_his_patients(), his_sync_patients(), ignore_follower_candidate(), import_his_patients() (+28 more)

### Community 2 - "now_vn_naive"
Cohesion: 0.06
Nodes (26): _b64url_decode(), _b64url_encode(), create_access_token(), decode_access_token(), hash_password(), verify_his_api_key(), verify_zalo_webhook_signature(), get_db() (+18 more)

### Community 3 - "oa_direct_service.py"
Cohesion: 0.13
Nodes (19): OAMessageLog, PatientOALink, create_or_update_patient_oa_link(), dashboard_send_oa_direct(), delete_patient_oa_link(), his_send_oa_direct(), list_oa_direct_logs(), list_patient_oa_links() (+11 more)

### Community 4 - "User"
Cohesion: 0.10
Nodes (28): get_current_user(), require_admin(), Base, serve_index(), CustomerTag, FAQItem, OATokenState, User (+20 more)

### Community 5 - "time_utils.py"
Cohesion: 0.11
Nodes (16): generate_template_xlsx(), get_budget_summary(), _get_current_oa_access_token(), get_template_cost_vnd(), get_template_id(), import_zns_batch(), _normalize_row_keys(), _parse_rows_from_file() (+8 more)

### Community 6 - "mapping_router.py"
Cohesion: 0.07
Nodes (37): verify_password(), ZNSLog, get_me(), login(), logout(), simulate_chatbot(), dashboard_send_zns(), download_template_xlsx() (+29 more)

### Community 7 - "ai_local.py"
Cohesion: 0.24
Nodes (7): _call_gemma_local(), _call_ollama_local(), _call_qwen_local(), check_ai_local_health(), generate_local_medical_reply(), _probe_endpoint(), static_medical_fallback_reply()

### Community 8 - "test_gateway.py"
Cohesion: 0.06
Nodes (10): _sign_webhook_body(), TestAuthAndRBAC, TestFollowerSyncAndHISAutoMapping, TestHandoverFAQTagsAndOA, TestHealthAndStatic, TestHISZNSIdempotencyAndBudget, TestOADirectV3, TestProductionPreflightAntiSilentMock (+2 more)

### Community 9 - "config.py"
Cohesion: 0.22
Nodes (7): _get_bool(), _get_env(), _get_float(), _get_int(), _parse_env_file(), reload_settings(), Settings

### Community 10 - "qr_service.py"
Cohesion: 0.07
Nodes (18): AppSetting, build_zalo_oa_url(), get_qr_follow_config(), handle_follow_event(), _normalize_vn_name(), _read_settings_map(), render_qr_bytes(), update_qr_follow_config() (+10 more)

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

- **Why does `User` connect `User` to `mapping_service.py`, `now_vn_naive`, `oa_direct_service.py`, `mapping_router.py`?**
  _High betweenness centrality (0.066) - this node is a cross-community bridge._
- **Are the 44 inferred relationships involving `User` (e.g. with `create_access_token()` and `get_current_user()`) actually correct?**
  _`User` has 44 INFERRED edges - model-reasoned connections that need verification._
- **Should `app.js` be split into smaller, more focused modules?**
  _Cohesion score 0.105175983436853 - nodes in this community are weakly interconnected._
- **Why does `now_vn_naive()` connect `now_vn_naive` to `mapping_service.py`, `oa_direct_service.py`, `User`, `time_utils.py`, `qr_service.py`?**
  _High betweenness centrality (0.042) - this node is a cross-community bridge._
- **Should `mapping_service.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08448540706605223 - nodes in this community are weakly interconnected._
- **Why does `format_vn_datetime()` connect `now_vn_naive` to `mapping_service.py`, `oa_direct_service.py`, `User`, `time_utils.py`, `mapping_router.py`, `qr_service.py`?**
  _High betweenness centrality (0.030) - this node is a cross-community bridge._
- **Should `now_vn_naive` be split into smaller, more focused modules?**
  _Cohesion score 0.05616509926854754 - nodes in this community are weakly interconnected._