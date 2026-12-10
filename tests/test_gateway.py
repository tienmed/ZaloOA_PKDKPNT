"""Comprehensive Unit, Integration, and Edge-Case Test Suite for Zalo OA Gateway."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from app import config as app_config
from app.services import ai_local as ai_local_service
from app.services.zalo_client import check_oa_direct_preflight, check_production_preflight, send_zns_via_zalo

VN_DATETIME_REGEX = re.compile(r"^\d{2}/\d{2}/\d{4}, \d{2}:\d{2}:\d{2}$")


def _sign_webhook_body(raw_body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


# =============================================================================
# 1. Health & Static Dashboard
# =============================================================================
class TestHealthAndStatic:
    def test_health_endpoint_returns_ok_and_vn_datetime(self, client: TestClient) -> None:
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["zalo_mode"] == "sandbox"
        assert VN_DATETIME_REGEX.match(data["server_time_vn"]), f"Unexpected VN time: {data['server_time_vn']}"

    def test_static_dashboard_assets_return_200(self, client: TestClient) -> None:
        for path in ("/", "/static/styles.css", "/static/app.js"):
            resp = client.get(path)
            assert resp.status_code == 200, f"Expected 200 for {path}, got {resp.status_code}"
            assert len(resp.content) > 0


# =============================================================================
# 2. Auth & RBAC
# =============================================================================
class TestAuthAndRBAC:
    def test_login_admin_and_cskh_success_and_wrong_password_401(self, client: TestClient) -> None:
        res_admin = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026"})
        assert res_admin.status_code == 200
        assert res_admin.json()["user"]["username"] == "admin"
        assert res_admin.json()["user"]["role"] == "admin"
        assert res_admin.json()["token"]

        res_cskh = client.post("/api/auth/login", json={"username": "cskh", "password": "Cskh@2026"})
        assert res_cskh.status_code == 200
        assert res_cskh.json()["user"]["username"] == "cskh"
        assert res_cskh.json()["user"]["role"] == "cskh"

        res_bad = client.post("/api/auth/login", json={"username": "admin", "password": "WrongPassword!"})
        assert res_bad.status_code == 401

    def test_auth_me_returns_user_info_and_rejects_missing_or_invalid_token(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
        cskh_headers: dict[str, str],
    ) -> None:
        assert client.get("/api/auth/me").status_code == 401
        assert client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.token"}).status_code == 401

        me_admin = client.get("/api/auth/me", headers=admin_headers)
        assert me_admin.status_code == 200
        assert me_admin.json()["username"] == "admin"
        assert me_admin.json()["role"] == "admin"

        me_cskh = client.get("/api/auth/me", headers=cskh_headers)
        assert me_cskh.status_code == 200
        assert me_cskh.json()["username"] == "cskh"
        assert me_cskh.json()["role"] == "cskh"

    def test_rbac_cskh_blocked_403_and_admin_allowed(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
        cskh_headers: dict[str, str],
    ) -> None:
        # Create a disposable FAQ to test DELETE permission
        created = client.post(
            "/api/faqs",
            headers=cskh_headers,
            json={
                "category": "Test RBAC",
                "question": "Câu hỏi kiểm tra phân quyền?",
                "keywords": "phan quyen, rbac",
                "answer": "Nội dung trả lời kiểm thử phân quyền.",
            },
        )
        assert created.status_code == 201
        faq_id = created.json()["id"]

        # CSKH cannot DELETE FAQ or refresh OA token
        del_cskh = client.delete(f"/api/faqs/{faq_id}", headers=cskh_headers)
        assert del_cskh.status_code == 403

        refresh_cskh = client.post("/api/oa/refresh-token", headers=cskh_headers)
        assert refresh_cskh.status_code == 403

        # Admin succeeds on both
        del_admin = client.delete(f"/api/faqs/{faq_id}", headers=admin_headers)
        assert del_admin.status_code == 200
        assert del_admin.json()["ok"] is True

        refresh_admin = client.post("/api/oa/refresh-token", headers=admin_headers)
        assert refresh_admin.status_code == 200
        assert refresh_admin.json()["token"]["status"] == "sandbox_active"


# =============================================================================
# 3. HIS API & ZNS Idempotency + Budget VNĐ
# =============================================================================
class TestHISZNSIdempotencyAndBudget:
    def test_his_zns_send_rejects_missing_or_wrong_api_key(self, client: TestClient) -> None:
        payload = {
            "phone": "0912345678",
            "template_type": "appointment",
            "template_data": {"patient_name": "Nguyễn Văn A"},
            "idempotency_key": "HIS-AUTH-001",
        }
        r_missing = client.post("/api/his/zns/send", json=payload)
        assert r_missing.status_code in (401, 403)

        r_wrong = client.post("/api/his/zns/send", json=payload, headers={"X-HIS-API-Key": "wrong-key"})
        assert r_wrong.status_code in (401, 403)

    def test_his_zns_send_phone_normalization_idempotency_and_dashboard_budget(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
        his_headers: dict[str, str],
    ) -> None:
        payload = {
            "phone": "0912345678",
            "template_type": "appointment",
            "template_data": {
                "patient_name": "Nguyễn Văn An",
                "appointment_time": "08:30 ngày 15/12/2026",
                "department": "Khoa Nội",
            },
            "idempotency_key": "HIS-APT-2026-0001",
        }

        # 1st send -> succeeds in sandbox mode with cost_vnd > 0
        r1 = client.post("/api/his/zns/send", json=payload, headers=his_headers)
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["status"] == "sent"
        assert d1["zalo_mode"] == "sandbox"
        assert d1["cost_vnd"] == 250
        assert d1["duplicate_skipped"] is False
        assert d1["message_id"] and d1["message_id"].startswith("sbx_zns_")
        assert VN_DATETIME_REGEX.match(d1["created_at_vn"])

        # Verify phone normalization 0912345678 -> 84912345678 in ZNS logs
        logs_resp = client.get("/api/zns/logs", headers=admin_headers)
        assert logs_resp.status_code == 200
        logs_data = logs_resp.json()
        assert logs_data["total"] == 1
        assert logs_data["items"][0]["phone"] == "84912345678"
        assert logs_data["items"][0]["idempotency_key"] == "HIS-APT-2026-0001"

        # 2nd send with same idempotency_key -> duplicate_skipped=True, cost_vnd=0
        r2 = client.post("/api/his/zns/send", json=payload, headers=his_headers)
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["duplicate_skipped"] is True
        assert d2["cost_vnd"] == 0
        assert d2["id"] == d1["id"]

        # Dashboard summary reflects exact spent_month_vnd, remaining_month_vnd, counts
        summary_resp = client.get("/api/dashboard/summary", headers=admin_headers)
        assert summary_resp.status_code == 200
        summary = summary_resp.json()
        assert summary["budget"]["monthly_budget_vnd"] == 1_000_000
        assert summary["budget"]["spent_month_vnd"] == 250
        assert summary["budget"]["remaining_month_vnd"] == 999_750
        assert summary["counts"]["zns_total"] == 1
        assert summary["counts"]["zns_sent"] == 1
        assert summary["counts"]["zns_failed"] == 0

    def test_zns_budget_exceeded_blocks_sending(
        self,
        client: TestClient,
        his_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(app_config.settings, "zns_monthly_budget_vnd", 200)
        resp = client.post(
            "/api/his/zns/send",
            headers=his_headers,
            json={
                "phone": "0912345678",
                "template_type": "appointment",
                "template_data": {"patient_name": "Bệnh nhân vượt hạn mức"},
                "idempotency_key": "HIS-BUDGET-BLOCK-01",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "blocked"
        assert data["error_code"] == "BUDGET_EXCEEDED"
        assert data["cost_vnd"] == 0


# =============================================================================
# 4. Excel/CSV Import & Template Download
# =============================================================================
class TestZNSImportAndTemplate:
    def test_download_template_xlsx_readable_by_openpyxl(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
    ) -> None:
        resp = client.get("/api/zns/template-xlsx?template_type=appointment", headers=admin_headers)
        assert resp.status_code == 200
        assert "spreadsheetml.sheet" in resp.headers.get("content-type", "")

        wb = load_workbook(io.BytesIO(resp.content))
        ws = wb.active
        headers = [cell.value for cell in ws[1]]
        assert headers == ["phone", "patient_name", "appointment_time", "department", "doctor_name", "idempotency_key"]
        assert ws.max_row >= 3

    def test_import_csv_with_valid_duplicate_and_invalid_phone_rows(
        self,
        client: TestClient,
        cskh_headers: dict[str, str],
    ) -> None:
        csv_content = (
            "phone,patient_name,appointment_time,department,doctor_name,idempotency_key\n"
            "0901234567,Nguyễn Văn A,08:00 16/12/2026,Khoa Nội,BS. Hùng,CSV-DUP-001\n"
            "0901234567,Nguyễn Văn A,08:00 16/12/2026,Khoa Nội,BS. Hùng,CSV-DUP-001\n"
            "12345,Người SĐT Lỗi,09:00 16/12/2026,Khoa Ngoại,BS. Lan,CSV-BAD-002\n"
            "0987654321,Trần Thị B,10:00 16/12/2026,Khoa Dược,DS. Mai,CSV-OK-003\n"
        ).encode("utf-8")

        resp = client.post(
            "/api/zns/import",
            headers=cskh_headers,
            data={"template_type": "appointment"},
            files={"file": ("batch.csv", csv_content, "text/csv")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_rows"] == 4
        assert data["sent_count"] == 2
        assert data["duplicate_count"] == 1
        assert data["failed_count"] == 1
        assert data["total_cost_vnd"] == 500

    def test_import_xlsx_with_valid_duplicate_and_invalid_phone_rows(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
    ) -> None:
        wb = Workbook()
        ws = wb.active
        ws.append(["phone", "patient_name", "visit_date", "department", "idempotency_key"])
        ws.append(["0911112222", "Lê Văn C", "16/12/2026", "Khoa Xét Nghiệm", "XLSX-KEY-01"])
        ws.append(["0911112222", "Lê Văn C", "16/12/2026", "Khoa Xét Nghiệm", "XLSX-KEY-01"])
        ws.append(["not-a-phone", "Lỗi SĐT", "16/12/2026", "Khoa Nội", "XLSX-KEY-02"])
        buf = io.BytesIO()
        wb.save(buf)

        resp = client.post(
            "/api/zns/import",
            headers=admin_headers,
            data={"template_type": "rating"},
            files={
                "file": (
                    "rating_batch.xlsx",
                    buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_rows"] == 3
        assert data["sent_count"] == 1
        assert data["duplicate_count"] == 1
        assert data["failed_count"] == 1
        assert data["total_cost_vnd"] == 220


# =============================================================================
# 5. Webhook Signature & Chatbot + Low Rating 1-3 Stars
# =============================================================================
class TestWebhookAndChatbot:
    def test_webhook_rejects_invalid_or_missing_signature(self, client: TestClient) -> None:
        payload = {"event_name": "follow", "follower": {"id": "z_user_001", "name": "Bệnh nhân A"}}
        raw = json.dumps(payload).encode("utf-8")

        r_no_sig = client.post("/api/zalo/webhook", content=raw, headers={"Content-Type": "application/json"})
        assert r_no_sig.status_code in (401, 403)

        r_bad_sig = client.post(
            "/api/zalo/webhook",
            content=raw,
            headers={"Content-Type": "application/json", "X-ZEvent-Signature": "deadbeef1234"},
        )
        assert r_bad_sig.status_code in (401, 403)

    def test_webhook_valid_signature_handles_follow_text_and_low_rating(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
    ) -> None:
        secret = app_config.settings.zalo_webhook_secret

        # 1) follow event
        follow_payload = {
            "event_name": "follow",
            "follower": {"id": "z_follow_01", "name": "Nguyễn Thị Hoa"},
        }
        raw_follow = json.dumps(follow_payload).encode("utf-8")
        r_follow = client.post(
            "/api/zalo/webhook",
            content=raw_follow,
            headers={
                "Content-Type": "application/json",
                "X-ZEvent-Signature": _sign_webhook_body(raw_follow, secret),
            },
        )
        assert r_follow.status_code == 200
        assert r_follow.json()["ok"] is True
        assert r_follow.json()["event_name"] == "follow"
        assert "Chào mừng" in r_follow.json()["reply_text"]

        # 2) user_send_text matching seeded FAQ
        text_payload = {
            "event_name": "user_send_text",
            "sender": {"id": "z_text_01", "name": "Trần Văn Nam"},
            "message": {"text": "Cho hỏi giờ làm việc và giờ khám bệnh?"},
        }
        raw_text = json.dumps(text_payload).encode("utf-8")
        r_text = client.post(
            "/api/zalo/webhook",
            content=raw_text,
            headers={
                "Content-Type": "application/json",
                "X-ZEvent-Signature": f"mac={_sign_webhook_body(raw_text, secret)}",
            },
        )
        assert r_text.status_code == 200
        assert r_text.json()["ok"] is True
        assert r_text.json()["source"] == "faq"

        # 3) user_feedback with 2 stars -> auto-creates open low_rating ticket (high priority)
        fb_payload = {
            "event_name": "user_feedback",
            "sender": {"id": "z_rate_02", "name": "Phạm Văn Bình"},
            "message": {"rate": 2, "note": "Thời gian chờ lấy số hơi lâu"},
        }
        raw_fb = json.dumps(fb_payload).encode("utf-8")
        r_fb = client.post(
            "/api/zalo/webhook",
            content=raw_fb,
            headers={
                "Content-Type": "application/json",
                "X-ZEvent-Signature": _sign_webhook_body(raw_fb, secret),
            },
        )
        assert r_fb.status_code == 200
        fb_data = r_fb.json()
        assert fb_data["ok"] is True
        assert fb_data["source"] == "low_rating_escalation"
        assert fb_data["handover_ticket_id"] is not None

        # Verify ticket exists in /api/handover as open low_rating
        tickets = client.get("/api/handover?status=open&ticket_type=low_rating", headers=admin_headers)
        assert tickets.status_code == 200
        items = tickets.json()["items"]
        assert len(items) == 1
        assert items[0]["id"] == fb_data["handover_ticket_id"]
        assert items[0]["ticket_type"] == "low_rating"
        assert items[0]["status"] == "open"
        assert items[0]["priority"] == "high"
        assert items[0]["rating_stars"] == 2

    def test_chatbot_simulate_faq_handover_and_static_medical_fallback(
        self,
        client: TestClient,
        cskh_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # 1) FAQ match (0đ)
        r_faq = client.post(
            "/api/chatbot/simulate",
            headers=cskh_headers,
            json={
                "zalo_user_id": "sim_u1",
                "sender_name": "Bệnh nhân FAQ",
                "text": "Đi khám BHYT cần mang giấy tờ gì?",
            },
        )
        assert r_faq.status_code == 200
        assert r_faq.json()["source"] == "faq"
        assert "CCCD" in r_faq.json()["reply_text"]

        # 2) Explicit handover request
        r_handover = client.post(
            "/api/chatbot/simulate",
            headers=cskh_headers,
            json={
                "zalo_user_id": "sim_u2",
                "sender_name": "Bệnh nhân Handover",
                "text": "Tôi muốn gặp nhân viên tư vấn ngay",
            },
        )
        assert r_handover.status_code == 200
        assert r_handover.json()["source"] == "handover_created"
        assert r_handover.json()["handover_ticket_id"] is not None

        # 3) Tier-1 Local AI unavailable -> deterministic Static Medical Fallback (NEVER calls Cloud AI)
        called_urls: list[str] = []

        class _OfflineLocalClient:
            def __init__(self, *args, **kwargs) -> None:
                pass

            def __enter__(self) -> "_OfflineLocalClient":
                return self

            def __exit__(self, exc_type, exc, tb) -> None:
                return None

            def post(self, url: str, *args, **kwargs):
                called_urls.append(str(url))
                raise httpx.ConnectError("Local AI endpoint unreachable")

        class _MockHttpxNamespace:
            Client = _OfflineLocalClient

        monkeypatch.setattr(ai_local_service, "httpx", _MockHttpxNamespace)

        r_fallback = client.post(
            "/api/chatbot/simulate",
            headers=cskh_headers,
            json={
                "zalo_user_id": "sim_u3",
                "sender_name": "Bệnh nhân Fallback",
                "text": "Hỏi về quy trình gửi xe máy tầng hầm khu C",
            },
        )
        assert r_fallback.status_code == 200
        fb_json = r_fallback.json()
        assert fb_json["source"] == "static_medical_fallback"
        assert "gặp nhân viên" in fb_json["reply_text"]
        assert app_config.settings.zalo_hotline in fb_json["reply_text"]
        # Ensure zero Cloud AI endpoints were ever contacted
        for url in called_urls:
            assert "openai.com" not in url
            assert "anthropic.com" not in url
            assert "googleapis.com" not in url


# =============================================================================
# 6. Handover Reply & Resolve + FAQ CRUD + Tags + AI Local Health + OA Status
# =============================================================================
class TestHandoverFAQTagsAndOA:
    def test_handover_reply_and_resolve_workflow(
        self,
        client: TestClient,
        cskh_headers: dict[str, str],
    ) -> None:
        # Trigger handover ticket
        sim = client.post(
            "/api/chatbot/simulate",
            headers=cskh_headers,
            json={
                "zalo_user_id": "z_ho_01",
                "sender_name": "Lê Minh Khoa",
                "text": "Cho tôi gặp nhân viên hỗ trợ đổi lịch",
            },
        )
        assert sim.status_code == 200
        ticket_id = sim.json()["handover_ticket_id"]
        assert ticket_id is not None

        # CSKH replies to ticket
        rep = client.post(
            f"/api/handover/{ticket_id}/reply",
            headers=cskh_headers,
            json={"message": "Chào anh Khoa, em đã hỗ trợ đổi lịch khám sang 09:00 ngày mai ạ."},
        )
        assert rep.status_code == 200
        rep_data = rep.json()
        assert rep_data["assigned_to"] == "cskh"
        assert any(m["sender"] == "cskh:cskh" and m.get("delivery_ok") is True for m in rep_data["messages"])

        # CSKH resolves ticket
        res = client.post(
            f"/api/handover/{ticket_id}/resolve",
            headers=cskh_headers,
            json={"resolution_note": "Đã đổi lịch khám thành công qua Zalo CS."},
        )
        assert res.status_code == 200
        res_data = res.json()
        assert res_data["status"] == "resolved"
        assert res_data["resolution_note"] == "Đã đổi lịch khám thành công qua Zalo CS."
        assert res_data["resolved_at_vn"] and VN_DATETIME_REGEX.match(res_data["resolved_at_vn"])

    def test_faq_crud_tags_ai_local_health_and_oa_status_refresh(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # FAQ Create -> List -> Update -> Delete
        list_before = client.get("/api/faqs", headers=admin_headers)
        assert list_before.status_code == 200
        initial_count = len(list_before.json()["items"])
        assert initial_count >= 6

        created = client.post(
            "/api/faqs",
            headers=admin_headers,
            json={
                "category": "Tiêm chủng",
                "question": "Cơ sở có tiêm vắc xin cúm mùa không?",
                "keywords": "tiem chung, vac xin, cum mua",
                "answer": "Có, phòng tiêm chủng làm việc từ Thứ 2 đến Thứ 7.",
                "sort_order": 10,
            },
        )
        assert created.status_code == 201
        faq_id = created.json()["id"]

        updated = client.put(
            f"/api/faqs/{faq_id}",
            headers=admin_headers,
            json={"answer": "Có, phòng tiêm chủng làm việc từ Thứ 2 đến Chủ Nhật (07:30 - 16:30)."},
        )
        assert updated.status_code == 200
        assert "Chủ Nhật" in updated.json()["answer"]

        deleted = client.delete(f"/api/faqs/{faq_id}", headers=admin_headers)
        assert deleted.status_code == 200
        assert deleted.json()["deleted_id"] == faq_id

        # Tags Create -> List -> Delete
        tag_created = client.post(
            "/api/tags",
            headers=admin_headers,
            json={
                "zalo_user_id": "z_vip_999",
                "customer_name": "Nguyễn Thị VIP",
                "phone": "0909888777",
                "tag_name": "Khách hàng VIP",
                "note": "Ưu tiên nhắc lịch tái khám định kỳ",
            },
        )
        assert tag_created.status_code == 201
        tag_id = tag_created.json()["id"]

        tag_list = client.get("/api/tags", headers=admin_headers)
        assert tag_list.status_code == 200
        assert any(t["id"] == tag_id for t in tag_list.json()["items"])

        tag_deleted = client.delete(f"/api/tags/{tag_id}", headers=admin_headers)
        assert tag_deleted.status_code == 200
        assert tag_deleted.json()["deleted_id"] == tag_id

        # AI Local Health (mock network probe inside ai_local to keep test fast & deterministic)
        class _OfflineProbeClient:
            def __init__(self, *args, **kwargs) -> None:
                pass

            def __enter__(self) -> "_OfflineProbeClient":
                return self

            def __exit__(self, exc_type, exc, tb) -> None:
                return None

            def get(self, url: str, *args, **kwargs):
                raise httpx.ConnectError("Offline in unit test")

        class _MockProbeHttpx:
            Client = _OfflineProbeClient

        monkeypatch.setattr(ai_local_service, "httpx", _MockProbeHttpx)
        ai_health = client.get("/api/ai-local/health", headers=admin_headers)
        assert ai_health.status_code == 200
        ai_data = ai_health.json()
        assert ai_data["cost_vnd"] == 0
        assert ai_data["fallback_mode"] == "static_medical_template"
        assert ai_data["active_provider"] == "static_medical_fallback"

        # OA Status & Refresh Token (sandbox)
        oa_status = client.get("/api/oa/status", headers=admin_headers)
        assert oa_status.status_code == 200
        assert oa_status.json()["zalo_mode"] == "sandbox"
        assert oa_status.json()["token"]["status"] == "sandbox_active"

        oa_refresh = client.post("/api/oa/refresh-token", headers=admin_headers)
        assert oa_refresh.status_code == 200
        assert oa_refresh.json()["token"]["status"] == "sandbox_active"
        assert VN_DATETIME_REGEX.match(oa_refresh.json()["token"]["last_refreshed_vn"])


# =============================================================================
# 7. Production Pre-flight Env Check (Anti-Silent-Mock)
# =============================================================================
class TestProductionPreflightAntiSilentMock:
    def test_production_mode_missing_env_returns_blocked_missing_env_no_silent_mock(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
        his_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(app_config.settings, "zalo_mode", "production")
        monkeypatch.setattr(app_config.settings, "zalo_app_id", "")
        monkeypatch.setattr(app_config.settings, "zalo_app_secret", "")
        monkeypatch.setattr(app_config.settings, "zns_template_appointment", "")

        # 1) Direct preflight unit check
        preflight = check_production_preflight()
        assert preflight["ready_for_production"] is False
        assert "ZALO_APP_ID" in preflight["missing_env"]
        assert "ZALO_APP_SECRET" in preflight["missing_env"]
        assert "ZNS_TEMPLATE_APPOINTMENT" in preflight["missing_env"]

        # 2) Direct client send_zns_via_zalo returns BLOCKED_MISSING_ENV (never ok=True)
        direct_res = send_zns_via_zalo(
            phone="84912345678",
            template_id="",
            template_data={"patient_name": "Test Prod"},
            tracking_id="PROD-DIRECT-001",
            access_token="dummy_token",
        )
        assert direct_res["ok"] is False
        assert direct_res["error_code"] == "BLOCKED_MISSING_ENV"
        assert "ZALO_APP_ID" in direct_res["missing_env"]
        assert "ZALO_APP_SECRET" in direct_res["missing_env"]

        # 3) HIS API endpoint returns status=blocked, error_code=BLOCKED_MISSING_ENV, cost_vnd=0
        api_res = client.post(
            "/api/his/zns/send",
            headers=his_headers,
            json={
                "phone": "0912345678",
                "template_type": "appointment",
                "template_data": {"patient_name": "Test Prod API"},
                "idempotency_key": "PROD-API-BLOCK-001",
            },
        )
        assert api_res.status_code == 200
        body = api_res.json()
        assert body["status"] == "blocked"
        assert body["zalo_mode"] == "production"
        assert body["error_code"] == "BLOCKED_MISSING_ENV"
        assert body["cost_vnd"] == 0
        assert body["message_id"] is None
        assert "ZALO_APP_ID" in (body["error_message"] or "")
        assert "ZALO_APP_SECRET" in (body["error_message"] or "")

        # 4) OA Refresh Token in production without credentials also returns BLOCKED_MISSING_ENV
        refresh_res = client.post("/api/oa/refresh-token", headers=admin_headers)
        assert refresh_res.status_code == 400
        detail = refresh_res.json()["detail"]
        assert detail["error_code"] == "BLOCKED_MISSING_ENV"
        assert "ZALO_APP_ID" in detail["missing_env"]
        assert "ZALO_APP_SECRET" in detail["missing_env"]


# =============================================================================
# 8. Direct Zalo OA API v3.0 (0đ / Không qua ZNS)
# =============================================================================
class TestOADirectV3:
    def test_seed_and_crud_patient_oa_links(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
    ) -> None:
        # 1) Verify seeded patient links
        resp = client.get("/api/oa-direct/links", headers=admin_headers)
        assert resp.status_code == 200
        items = resp.json()["items"]
        by_uid = {item["zalo_user_id"]: item for item in items}
        assert "zalo_bn_001" in by_uid
        assert "zalo_bn_002" in by_uid
        assert by_uid["zalo_bn_001"]["within_48h_free"] is True
        assert by_uid["zalo_bn_002"]["within_48h_free"] is False
        assert VN_DATETIME_REGEX.match(by_uid["zalo_bn_001"]["created_at_vn"])

        # 2) Create a new patient link with 09... phone -> normalized to 849...
        created = client.post(
            "/api/oa-direct/links",
            headers=admin_headers,
            json={
                "zalo_user_id": "zalo_bn_new_003",
                "phone": "0912000333",
                "patient_code": "BN003",
                "display_name": "Nguyễn Thị Cẩm",
                "is_follower": True,
            },
        )
        assert created.status_code == 200
        created_data = created.json()
        assert created_data["zalo_user_id"] == "zalo_bn_new_003"
        assert created_data["phone"] == "84912000333"
        assert created_data["patient_code"] == "BN003"
        assert created_data["within_48h_free"] is True
        link_id = created_data["id"]

        # 3) Upsert (update) same zalo_user_id with new phone & display_name
        updated = client.post(
            "/api/oa-direct/links",
            headers=admin_headers,
            json={
                "zalo_user_id": "zalo_bn_new_003",
                "phone": "0988111222",
                "patient_code": "BN003-UPD",
                "display_name": "Nguyễn Thị Cẩm (Đã cập nhật)",
                "is_follower": True,
            },
        )
        assert updated.status_code == 200
        upd_data = updated.json()
        assert upd_data["id"] == link_id
        assert upd_data["phone"] == "84988111222"
        assert upd_data["patient_code"] == "BN003-UPD"

        # 4) Delete link succeeds and removes it from list
        deleted = client.delete(f"/api/oa-direct/links/{link_id}", headers=admin_headers)
        assert deleted.status_code == 200
        assert deleted.json()["ok"] is True

        after_del = client.get("/api/oa-direct/links?q=zalo_bn_new_003", headers=admin_headers)
        assert after_del.status_code == 200
        assert len(after_del.json()["items"]) == 0

    def test_oa_direct_send_auto_channel_his_and_idempotency(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
        his_headers: dict[str, str],
    ) -> None:
        # Reject HIS OA send without valid X-HIS-API-Key
        r_unauth = client.post(
            "/api/his/oa/send",
            json={"zalo_user_id": "zalo_bn_001", "message": "Test auth"},
        )
        assert r_unauth.status_code in (401, 403)

        # 1) Send to zalo_bn_001 (within 48h) via Dashboard -> auto picks oa_cs, cost 0đ
        r_cs = client.post(
            "/api/oa-direct/send",
            headers=admin_headers,
            json={
                "zalo_user_id": "zalo_bn_001",
                "channel_type": "auto",
                "delivery_strategy": "oa_only",
                "title": "Nhắc lịch tái khám",
                "message": "Mời Anh/Chị tái khám lúc 08:30 ngày mai tại Khoa Nội.",
                "idempotency_key": "OA-AUTO-CS-001",
            },
        )
        assert r_cs.status_code == 200
        d_cs = r_cs.json()
        assert d_cs["status"] == "sent"
        assert d_cs["channel_used"] == "oa_cs"
        assert d_cs["cost_vnd"] == 0
        assert d_cs["duplicate_skipped"] is False
        assert d_cs["message_id"] and d_cs["message_id"].startswith("sbx_cs_")
        assert VN_DATETIME_REGEX.match(d_cs["created_at_vn"])

        # 2) Send to zalo_bn_001 via HIS endpoint -> also auto picks oa_cs, cost 0đ
        r_his_cs = client.post(
            "/api/his/oa/send",
            headers=his_headers,
            json={
                "zalo_user_id": "zalo_bn_001",
                "channel_type": "auto",
                "delivery_strategy": "oa_only",
                "message": "Thông báo từ HIS: Kết quả xét nghiệm đã sẵn sàng.",
                "idempotency_key": "HIS-OA-AUTO-CS-002",
            },
        )
        assert r_his_cs.status_code == 200
        d_his_cs = r_his_cs.json()
        assert d_his_cs["status"] == "sent"
        assert d_his_cs["channel_used"] == "oa_cs"
        assert d_his_cs["cost_vnd"] == 0

        # 3) Send to zalo_bn_002 (over 48h) -> auto picks oa_transaction, cost 0đ
        r_tx = client.post(
            "/api/oa-direct/send",
            headers=admin_headers,
            json={
                "zalo_user_id": "zalo_bn_002",
                "channel_type": "auto",
                "delivery_strategy": "oa_only",
                "title": "Kết quả Cận lâm sàng",
                "message": "Kết quả X-quang của Quý khách đã có trên hệ thống.",
                "idempotency_key": "OA-AUTO-TX-001",
            },
        )
        assert r_tx.status_code == 200
        d_tx = r_tx.json()
        assert d_tx["status"] == "sent"
        assert d_tx["channel_used"] == "oa_transaction"
        assert d_tx["cost_vnd"] == 0
        assert d_tx["duplicate_skipped"] is False
        assert d_tx["message_id"] and d_tx["message_id"].startswith("sbx_tx_")

        # 4) Duplicate idempotency_key -> duplicate_skipped=True, cost_vnd=0
        r_dup = client.post(
            "/api/oa-direct/send",
            headers=admin_headers,
            json={
                "zalo_user_id": "zalo_bn_001",
                "channel_type": "auto",
                "delivery_strategy": "oa_only",
                "message": "Tin gửi lại trùng khóa",
                "idempotency_key": "OA-AUTO-CS-001",
            },
        )
        assert r_dup.status_code == 200
        d_dup = r_dup.json()
        assert d_dup["duplicate_skipped"] is True
        assert d_dup["cost_vnd"] == 0
        assert d_dup["id"] == d_cs["id"]

    def test_unlinked_patient_oa_only_vs_oa_then_zns_fallback(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
    ) -> None:
        # 1) oa_only with unlinked phone -> status=unlinked, error_code=PATIENT_NOT_LINKED_OA, cost_vnd=0
        r_only = client.post(
            "/api/oa-direct/send",
            headers=admin_headers,
            json={
                "phone": "0933444555",
                "channel_type": "auto",
                "delivery_strategy": "oa_only",
                "message": "Nhắc lịch khám cho bệnh nhân chưa liên kết OA",
                "idempotency_key": "OA-UNLINKED-ONLY-001",
            },
        )
        assert r_only.status_code == 200
        d_only = r_only.json()
        assert d_only["status"] == "unlinked"
        assert d_only["error_code"] == "PATIENT_NOT_LINKED_OA"
        assert d_only["cost_vnd"] == 0
        assert d_only["phone"] == "84933444555"

        # 2) oa_then_zns with unlinked phone -> fallback_zns, channel_used=zns_fallback, cost_vnd > 0
        r_fb = client.post(
            "/api/oa-direct/send",
            headers=admin_headers,
            json={
                "phone": "0933444666",
                "patient_code": "BN_UNLINKED_01",
                "channel_type": "auto",
                "delivery_strategy": "oa_then_zns",
                "title": "Nhắc lịch khám",
                "message": "Mời Quý khách đến khám đúng giờ.",
                "idempotency_key": "OA-UNLINKED-FB-001",
            },
        )
        assert r_fb.status_code == 200
        d_fb = r_fb.json()
        assert d_fb["status"] == "fallback_zns"
        assert d_fb["channel_used"] == "zns_fallback"
        assert d_fb["cost_vnd"] > 0
        assert d_fb["message_id"] and d_fb["message_id"].startswith("sbx_zns_")

    def test_chatbot_auto_link_patient_oa(
        self,
        client: TestClient,
        cskh_headers: dict[str, str],
    ) -> None:
        sim = client.post(
            "/api/chatbot/simulate",
            headers=cskh_headers,
            json={
                "zalo_user_id": "zalo_chat_link_999",
                "sender_name": "Trần Văn Liên Kết",
                "text": "LK 0988777666 BN999",
            },
        )
        assert sim.status_code == 200
        sim_data = sim.json()
        assert sim_data["source"] == "oa_link"
        assert "84988777666" in sim_data["reply_text"]
        assert "BN999" in sim_data["reply_text"]

        # Verify record is persisted in GET /api/oa-direct/links?q=84988777666 with within_48h_free=True
        links_resp = client.get("/api/oa-direct/links?q=84988777666", headers=cskh_headers)
        assert links_resp.status_code == 200
        items = links_resp.json()["items"]
        assert len(items) == 1
        assert items[0]["zalo_user_id"] == "zalo_chat_link_999"
        assert items[0]["phone"] == "84988777666"
        assert items[0]["patient_code"] == "BN999"
        assert items[0]["within_48h_free"] is True

    def test_oa_direct_logs_and_production_preflight_no_zns_template_required(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # 1) Create logs in sandbox and verify GET /api/oa-direct/logs + filters
        client.post(
            "/api/oa-direct/send",
            headers=admin_headers,
            json={
                "zalo_user_id": "zalo_bn_001",
                "channel_type": "auto",
                "delivery_strategy": "oa_only",
                "message": "Tin log CS kiểm thử",
                "idempotency_key": "OA-LOG-CS-01",
            },
        )
        client.post(
            "/api/oa-direct/send",
            headers=admin_headers,
            json={
                "phone": "0944555666",
                "channel_type": "auto",
                "delivery_strategy": "oa_only",
                "message": "Tin log unlinked kiểm thử",
                "idempotency_key": "OA-LOG-UNL-02",
            },
        )

        logs_all = client.get("/api/oa-direct/logs", headers=admin_headers)
        assert logs_all.status_code == 200
        all_data = logs_all.json()
        assert all_data["total"] == 2
        assert len(all_data["items"]) == 2
        assert VN_DATETIME_REGEX.match(all_data["items"][0]["created_at_vn"])

        logs_cs = client.get("/api/oa-direct/logs?status=sent&channel_type=oa_cs&q=OA-LOG-CS-01", headers=admin_headers)
        assert logs_cs.status_code == 200
        assert logs_cs.json()["total"] == 1
        assert logs_cs.json()["items"][0]["idempotency_key"] == "OA-LOG-CS-01"

        # 2) Production Pre-flight for Direct OA: missing ZALO_APP_ID -> BLOCKED_MISSING_ENV, NO ZNS_TEMPLATE_* required
        monkeypatch.setattr(app_config.settings, "zalo_mode", "production")
        monkeypatch.setattr(app_config.settings, "zalo_app_id", "")
        monkeypatch.setattr(app_config.settings, "zalo_app_secret", "valid-app-secret")
        monkeypatch.setattr(app_config.settings, "zalo_webhook_secret", "valid-webhook-secret")
        monkeypatch.setattr(app_config.settings, "zns_template_appointment", "")
        monkeypatch.setattr(app_config.settings, "zns_template_result", "")
        monkeypatch.setattr(app_config.settings, "zns_template_rating", "")

        pf_missing = check_oa_direct_preflight()
        assert pf_missing["ready_for_oa_direct"] is False
        assert pf_missing["missing_env"] == ["ZALO_APP_ID"]
        assert not any(k.startswith("ZNS_TEMPLATE_") for k in pf_missing["missing_env"])

        api_blocked = client.post(
            "/api/oa-direct/send",
            headers=admin_headers,
            json={
                "zalo_user_id": "zalo_bn_001",
                "channel_type": "auto",
                "delivery_strategy": "oa_only",
                "message": "Test production preflight Direct OA",
                "idempotency_key": "OA-PROD-BLOCKED-01",
            },
        )
        assert api_blocked.status_code == 200
        blocked_body = api_blocked.json()
        assert blocked_body["status"] == "failed"
        assert blocked_body["zalo_mode"] == "production"
        assert blocked_body["error_code"] == "BLOCKED_MISSING_ENV"
        assert blocked_body["cost_vnd"] == 0
        assert "ZALO_APP_ID" in (blocked_body["error_message"] or "")
        assert "ZNS_TEMPLATE_" not in (blocked_body["error_message"] or "")

        # 3) When ZALO_APP_ID/SECRET/WEBHOOK_SECRET are set (even with empty ZNS_TEMPLATE_*), Direct OA preflight is READY
        monkeypatch.setattr(app_config.settings, "zalo_app_id", "valid-app-id")
        pf_ready = check_oa_direct_preflight()
        assert pf_ready["ready_for_oa_direct"] is True
        assert pf_ready["missing_env"] == []


# =============================================================================
# 9. Follower Sync Zalo OA & 3-Tier HIS Patient Auto-Mapping
# =============================================================================
class TestFollowerSyncAndHISAutoMapping:
    def test_sync_followers_three_tier_automap_summary_and_candidates(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
    ) -> None:
        # 1) Trigger follower sync & 3-tier auto-mapping
        sync_resp = client.post("/api/mapping/sync-followers", headers=admin_headers)
        assert sync_resp.status_code == 200
        sync_data = sync_resp.json()
        assert sync_data["zalo_mode"] == "sandbox"
        assert sync_data["total_followers"] == 5
        assert sync_data["auto_mapped_phone"] == 2
        assert sync_data["suggested_name"] == 2
        assert sync_data["unmatched"] == 1
        assert sync_data["error_code"] is None
        assert VN_DATETIME_REGEX.match(sync_data["synced_at_vn"])

        # 2) Verify GET /api/mapping/summary
        summary_resp = client.get("/api/mapping/summary", headers=admin_headers)
        assert summary_resp.status_code == 200
        summary = summary_resp.json()
        assert summary["total_his_patients"] >= 4
        assert summary["total_followers"] == 5
        assert summary["auto_mapped_phone"] == 2
        assert summary["confirmed"] == 0
        assert summary["suggested_name"] == 2
        assert summary["unmatched"] == 1

        # 3) Verify Tier-1 auto-mapped followers (zalo_flw_001 -> BN2026101, zalo_flw_002 -> BN2026102)
        all_cand_resp = client.get("/api/mapping/candidates", headers=admin_headers)
        assert all_cand_resp.status_code == 200
        all_candidates = {item["zalo_user_id"]: item for item in all_cand_resp.json()["items"]}
        assert len(all_candidates) == 5

        assert all_candidates["zalo_flw_001"]["match_status"] == "auto_mapped_phone"
        assert all_candidates["zalo_flw_001"]["matched_patient_code"] == "BN2026101"
        assert all_candidates["zalo_flw_001"]["match_score"] == 100

        assert all_candidates["zalo_flw_002"]["match_status"] == "auto_mapped_phone"
        assert all_candidates["zalo_flw_002"]["matched_patient_code"] == "BN2026102"
        assert all_candidates["zalo_flw_002"]["match_score"] == 100

        assert all_candidates["zalo_flw_005"]["match_status"] == "unmatched"
        assert all_candidates["zalo_flw_005"]["match_score"] == 0

        # Verify Tier-1 auto-mapped records were persisted in GET /api/oa-direct/links
        links_resp = client.get("/api/oa-direct/links", headers=admin_headers)
        assert links_resp.status_code == 200
        links_by_uid = {item["zalo_user_id"]: item for item in links_resp.json()["items"]}
        assert "zalo_flw_001" in links_by_uid
        assert links_by_uid["zalo_flw_001"]["patient_code"] == "BN2026101"
        assert "zalo_flw_002" in links_by_uid
        assert links_by_uid["zalo_flw_002"]["patient_code"] == "BN2026102"

        # 4) Verify GET /api/mapping/candidates?status=suggested_name (zalo_flw_003 & zalo_flw_004)
        sugg_resp = client.get("/api/mapping/candidates?status=suggested_name", headers=admin_headers)
        assert sugg_resp.status_code == 200
        sugg_data = sugg_resp.json()
        assert sugg_data["total"] == 2
        sugg_by_uid = {item["zalo_user_id"]: item for item in sugg_data["items"]}
        assert set(sugg_by_uid.keys()) == {"zalo_flw_003", "zalo_flw_004"}
        assert sugg_by_uid["zalo_flw_003"]["matched_patient_code"] == "BN2026103"
        assert sugg_by_uid["zalo_flw_003"]["match_score"] >= 70
        assert sugg_by_uid["zalo_flw_004"]["matched_patient_code"] == "BN2026104"
        assert sugg_by_uid["zalo_flw_004"]["match_score"] >= 70

    def test_tier3_confirm_request_info_and_ignore_actions(
        self,
        client: TestClient,
        cskh_headers: dict[str, str],
    ) -> None:
        sync_resp = client.post("/api/mapping/sync-followers", headers=cskh_headers)
        assert sync_resp.status_code == 200

        cand_resp = client.get("/api/mapping/candidates", headers=cskh_headers)
        assert cand_resp.status_code == 200
        by_uid = {item["zalo_user_id"]: item for item in cand_resp.json()["items"]}

        # 1) 1-click Confirm for zalo_flw_003 -> confirmed & added to /api/oa-direct/links
        flw3_id = by_uid["zalo_flw_003"]["id"]
        confirm_resp = client.post(f"/api/mapping/candidates/{flw3_id}/confirm", headers=cskh_headers)
        assert confirm_resp.status_code == 200
        confirm_data = confirm_resp.json()
        assert confirm_data["match_status"] == "confirmed"
        assert confirm_data["matched_patient_code"] == "BN2026103"
        assert confirm_data["match_score"] == 100

        links_resp = client.get("/api/oa-direct/links?q=zalo_flw_003", headers=cskh_headers)
        assert links_resp.status_code == 200
        links = links_resp.json()["items"]
        assert len(links) == 1
        assert links[0]["zalo_user_id"] == "zalo_flw_003"
        assert links[0]["patient_code"] == "BN2026103"

        # 2) Request-info for zalo_flw_005 -> ok=True & info_requested_vn matches VN datetime format
        flw5_id = by_uid["zalo_flw_005"]["id"]
        req_resp = client.post(f"/api/mapping/candidates/{flw5_id}/request-info", headers=cskh_headers)
        assert req_resp.status_code == 200
        req_data = req_resp.json()
        assert req_data["ok"] is True
        assert req_data["info_requested_vn"] is not None
        assert VN_DATETIME_REGEX.match(req_data["info_requested_vn"])

        # 3) Ignore for zalo_flw_004 -> match_status == "ignored"
        flw4_id = by_uid["zalo_flw_004"]["id"]
        ign_resp = client.post(f"/api/mapping/candidates/{flw4_id}/ignore", headers=cskh_headers)
        assert ign_resp.status_code == 200
        assert ign_resp.json()["match_status"] == "ignored"

        # Verify summary reflects updated statuses
        summary = client.get("/api/mapping/summary", headers=cskh_headers).json()
        assert summary["confirmed"] == 1
        assert summary["suggested_name"] == 0
        assert summary["unmatched"] == 1

    def test_tier2_webhook_user_submit_info_auto_maps_his_and_upgrades_candidate(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
    ) -> None:
        # Sync followers first so zalo_flw_005 exists as unmatched
        sync_resp = client.post("/api/mapping/sync-followers", headers=admin_headers)
        assert sync_resp.status_code == 200

        secret = app_config.settings.zalo_webhook_secret
        payload = {
            "event_name": "user_submit_info",
            "sender": {"id": "zalo_flw_005"},
            "info": {"phone": "0933444555", "name": "Hoàng Văn Em"},
        }
        raw_body = json.dumps(payload).encode("utf-8")
        wh_resp = client.post(
            "/api/zalo/webhook",
            content=raw_body,
            headers={
                "Content-Type": "application/json",
                "X-ZEvent-Signature": _sign_webhook_body(raw_body, secret),
            },
        )
        assert wh_resp.status_code == 200
        wh_data = wh_resp.json()
        assert wh_data["ok"] is True
        assert wh_data["event_name"] == "user_submit_info"
        assert wh_data["source"] == "user_submit_info"
        assert "BN2026103" in wh_data["reply_text"]

        # Verify PatientOALink was created/updated with BN2026103 & normalized phone 84933444555
        links_resp = client.get("/api/oa-direct/links?q=zalo_flw_005", headers=admin_headers)
        assert links_resp.status_code == 200
        links = links_resp.json()["items"]
        assert len(links) == 1
        assert links[0]["zalo_user_id"] == "zalo_flw_005"
        assert links[0]["phone"] == "84933444555"
        assert links[0]["patient_code"] == "BN2026103"
        assert links[0]["within_48h_free"] is True

        # Verify candidate zalo_flw_005 upgraded to auto_mapped_phone with match_score == 100
        cand_resp = client.get("/api/mapping/candidates?q=zalo_flw_005", headers=admin_headers)
        assert cand_resp.status_code == 200
        cands = cand_resp.json()["items"]
        assert len(cands) == 1
        assert cands[0]["zalo_user_id"] == "zalo_flw_005"
        assert cands[0]["match_status"] == "auto_mapped_phone"
        assert cands[0]["match_score"] == 100
        assert cands[0]["matched_patient_code"] == "BN2026103"
        assert cands[0]["shared_phone"] == "84933444555"

    def test_his_patient_sync_api_template_xlsx_and_csv_import(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
        his_headers: dict[str, str],
    ) -> None:
        # 1) POST /api/his/patients/sync rejects missing/invalid X-HIS-API-Key
        new_patient_payload = {
            "patients": [
                {
                    "patient_code": "BN2026901",
                    "full_name": "Đỗ Thị Kim Anh",
                    "phone": "0919888777",
                    "department": "Khoa Da liễu",
                }
            ]
        }
        r_unauth = client.post("/api/his/patients/sync", json=new_patient_payload)
        assert r_unauth.status_code in (401, 403)

        r_sync = client.post("/api/his/patients/sync", headers=his_headers, json=new_patient_payload)
        assert r_sync.status_code == 200
        sync_body = r_sync.json()
        assert sync_body["synced_count"] == 1
        assert sync_body["created_count"] == 1
        assert sync_body["updated_count"] == 0

        list_synced = client.get("/api/mapping/his-patients?q=BN2026901", headers=admin_headers)
        assert list_synced.status_code == 200
        synced_items = list_synced.json()["items"]
        assert len(synced_items) == 1
        assert synced_items[0]["patient_code"] == "BN2026901"
        assert synced_items[0]["phone"] == "84919888777"
        assert VN_DATETIME_REGEX.match(synced_items[0]["updated_at_vn"])

        # 2) GET /api/mapping/his-patients/template-xlsx returns valid .xlsx readable by openpyxl
        tpl_resp = client.get("/api/mapping/his-patients/template-xlsx", headers=admin_headers)
        assert tpl_resp.status_code == 200
        assert "spreadsheetml.sheet" in tpl_resp.headers.get("content-type", "")
        wb = load_workbook(io.BytesIO(tpl_resp.content))
        ws = wb.active
        headers = [cell.value for cell in ws[1]]
        assert headers == ["patient_code", "full_name", "phone", "department"]
        assert ws.max_row >= 3

        # 3) POST /api/mapping/his-patients/import with .csv updates GET /api/mapping/his-patients
        csv_bytes = (
            "patient_code,full_name,phone,department\n"
            "BN2026902,Ngô Quốc Bảo,0966111222,Khoa Mắt\n"
            "BN2026903,Bùi Thị Lan,0977333444,Khoa Tai Mũi Họng\n"
            "BN2026904,Người SĐT Lỗi,12345,Khoa Nội\n"
        ).encode("utf-8")
        imp_resp = client.post(
            "/api/mapping/his-patients/import",
            headers=admin_headers,
            files={"file": ("his_patients.csv", csv_bytes, "text/csv")},
        )
        assert imp_resp.status_code == 200
        imp_data = imp_resp.json()
        assert imp_data["total_rows"] == 3
        assert imp_data["synced_count"] == 2
        assert imp_data["skipped_count"] == 1

        list_after = client.get("/api/mapping/his-patients", headers=admin_headers)
        assert list_after.status_code == 200
        by_code = {item["patient_code"]: item for item in list_after.json()["items"]}
        assert "BN2026902" in by_code
        assert by_code["BN2026902"]["phone"] == "84966111222"
        assert "BN2026903" in by_code
        assert by_code["BN2026903"]["phone"] == "84977333444"
        assert "BN2026904" not in by_code

    def test_qr_config_rbac_and_qr_image_png_svg_downloads(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
        cskh_headers: dict[str, str],
    ) -> None:
        # 1) Both CSKH and Admin can read QR config
        r_get = client.get("/api/oa/qr-config", headers=cskh_headers)
        assert r_get.status_code == 200
        cfg = r_get.json()
        assert cfg["zalo_url"] == f"https://zalo.me/{app_config.settings.zalo_oa_id}"
        assert cfg["auto_request_info_on_follow"] is True
        assert cfg["qr_svg_data_uri"].startswith("data:image/svg+xml;base64,")

        # 2) CSKH blocked from modifying QR config (403); Admin allowed (200)
        update_payload = {
            "auto_request_info_on_follow": True,
            "follow_request_title": "Chia sẻ SĐT Zalo nhận lịch khám",
            "follow_request_subtitle": "Bấm 1 nút Chia sẻ — SĐT điền sẵn từ Zalo.",
            "qr_standee_headline": "QUÉT QR PHÒNG KHÁM ĐA KHOA",
            "qr_standee_subtext": "Nhận kết quả & đặt lịch 0đ trên Zalo",
        }
        r_cskh_put = client.put("/api/oa/qr-config", headers=cskh_headers, json=update_payload)
        assert r_cskh_put.status_code == 403

        r_admin_put = client.put("/api/oa/qr-config", headers=admin_headers, json=update_payload)
        assert r_admin_put.status_code == 200
        updated = r_admin_put.json()
        assert updated["follow_request_title"] == "Chia sẻ SĐT Zalo nhận lịch khám"
        assert updated["qr_standee_headline"] == "QUÉT QR PHÒNG KHÁM ĐA KHOA"
        assert updated["updated_at_vn"] != ""

        # 3) Download crisp PNG and SVG QR images
        r_png = client.get("/api/oa/qr-image?format=png&scale=10", headers=cskh_headers)
        assert r_png.status_code == 200
        assert r_png.headers.get("content-type") == "image/png"
        assert r_png.content[:8] == b"\x89PNG\r\n\x1a\n"

        r_svg = client.get("/api/oa/qr-image?format=svg&scale=8", headers=cskh_headers)
        assert r_svg.status_code == 200
        assert "image/svg+xml" in (r_svg.headers.get("content-type") or "")
        assert b"<svg" in r_svg.content

    def test_follow_auto_request_phone_toggle_and_qr_simulate_e2e(
        self,
        client: TestClient,
        admin_headers: dict[str, str],
    ) -> None:
        secret = app_config.settings.zalo_webhook_secret

        # 1) Follow webhook with auto_request_info_on_follow=True sends welcome + request_user_info card
        follow_payload = {
            "event_name": "follow",
            "follower": {"id": "z_qr_follow_01", "name": "Phạm Minh Tuấn"},
        }
        raw_follow = json.dumps(follow_payload).encode("utf-8")
        r_on = client.post(
            "/api/zalo/webhook",
            content=raw_follow,
            headers={
                "Content-Type": "application/json",
                "X-ZEvent-Signature": _sign_webhook_body(raw_follow, secret),
            },
        )
        assert r_on.status_code == 200
        d_on = r_on.json()
        assert d_on["ok"] is True
        assert d_on["auto_request_info"] is True
        assert d_on["request_info_send"]["ok"] is True
        assert d_on["candidate_id"] is not None

        # 2) Toggle auto_request_info_on_follow=False -> follow sends welcome only, skips request_user_info
        r_off_cfg = client.put(
            "/api/oa/qr-config",
            headers=admin_headers,
            json={"auto_request_info_on_follow": False},
        )
        assert r_off_cfg.status_code == 200
        assert r_off_cfg.json()["auto_request_info_on_follow"] is False

        follow_payload_2 = {
            "event_name": "follow",
            "follower": {"id": "z_qr_follow_02", "name": "Lê Hồng Ngọc"},
        }
        raw_follow_2 = json.dumps(follow_payload_2).encode("utf-8")
        r_off = client.post(
            "/api/zalo/webhook",
            content=raw_follow_2,
            headers={
                "Content-Type": "application/json",
                "X-ZEvent-Signature": _sign_webhook_body(raw_follow_2, secret),
            },
        )
        assert r_off.status_code == 200
        d_off = r_off.json()
        assert d_off["auto_request_info"] is False
        assert d_off["request_info_send"] is None

        # 3) Re-enable and run 2-step QR simulate endpoint (follow + share Zalo phone)
        client.put(
            "/api/oa/qr-config",
            headers=admin_headers,
            json={"auto_request_info_on_follow": True},
        )
        r_sim = client.post(
            "/api/oa/qr-simulate-follow",
            headers=admin_headers,
            json={
                "zalo_user_id": "z_qr_e2e_01",
                "sender_name": "Nguyễn Thị Lan",
                "simulate_phone": "0912345678",
            },
        )
        assert r_sim.status_code == 200
        sim = r_sim.json()
        assert sim["ok"] is True
        assert sim["step1_follow"]["auto_request_info"] is True
        assert sim["step1_follow"]["request_info_send"]["ok"] is True
        assert sim["step2_share_phone"] is not None
        assert sim["step2_share_phone"]["source"] == "user_submit_info"

    def test_google_sheet_webhook_sync_skipped_and_pushed(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from app.services import google_sheet_service

        # 1) Skipped cleanly when GOOGLE_SHEET_WEBHOOK_URL is empty
        monkeypatch.setattr(app_config.settings, "google_sheet_webhook_url", "")
        res_skip = google_sheet_service.push_event_to_google_sheet(
            event_type="user_submit_info",
            zalo_user_id="z_gs_01",
            display_name="Trần Minh Khoa",
            phone="84901234567",
        )
        assert res_skip["ok"] is False
        assert res_skip["skipped"] is True

        # 2) Sends JSON payload with follow_redirects=True when configured
        captured: dict[str, object] = {}

        class _FakeResp:
            status_code = 200

        class _FakeClient:
            def __init__(self, *args, **kwargs):
                captured["follow_redirects"] = kwargs.get("follow_redirects")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def post(self, url, json=None, headers=None):
                captured["url"] = url
                captured["json"] = json
                return _FakeResp()

        monkeypatch.setattr(
            app_config.settings,
            "google_sheet_webhook_url",
            "https://script.google.com/macros/s/demo-exec/exec",
        )
        monkeypatch.setattr(app_config.settings, "google_sheet_webhook_secret", "gs-secret-123")
        monkeypatch.setattr(google_sheet_service.httpx, "Client", _FakeClient)

        res_ok = google_sheet_service.push_event_to_google_sheet(
            event_type="user_submit_info",
            zalo_user_id="z_gs_01",
            display_name="Trần Minh Khoa",
            phone="84901234567",
            patient_code="BN2026001",
            match_status="auto_mapped_phone",
        )
        assert res_ok["ok"] is True
        assert captured["follow_redirects"] is True
        assert captured["url"] == "https://script.google.com/macros/s/demo-exec/exec"
        assert captured["json"]["phone"] == "84901234567"
        assert captured["json"]["secret"] == "gs-secret-123"
