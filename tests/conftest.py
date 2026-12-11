"""Pytest fixtures using isolated temporary SQLite databases (never touching data/gateway.db)."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Generator
from pathlib import Path

# Set a temporary DATABASE_URL BEFORE importing app.database so data/gateway.db is never touched.
_BOOTSTRAP_DB_PATH = Path(tempfile.gettempdir()) / "zalo_oa_gateway_pytest_bootstrap.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_BOOTSTRAP_DB_PATH.as_posix()}"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import config as app_config
from app import database as app_database
from app import main as app_main


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient backed by a fresh per-test SQLite database in tmp_path."""
    db_path = tmp_path / "test_gateway.db"
    db_url = f"sqlite:///{db_path.as_posix()}"

    test_engine = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, expire_on_commit=False)

    monkeypatch.setattr(app_database, "engine", test_engine)
    monkeypatch.setattr(app_database, "SessionLocal", TestSessionLocal)
    monkeypatch.setattr(app_main, "SessionLocal", TestSessionLocal)

    # Deterministic sandbox test settings (independent of local .env.local overrides)
    monkeypatch.setattr(app_config.settings, "database_url", db_url)
    monkeypatch.setattr(app_config.settings, "zalo_mode", "sandbox")
    monkeypatch.setattr(app_config.settings, "zalo_oa_id", "251005438065116569")
    monkeypatch.setattr(app_config.settings, "zalo_oa_name", "Zalo OA Y Tế Test")
    monkeypatch.setattr(app_config.settings, "zalo_facility_name", "Bệnh viện Test Nội Viện")
    monkeypatch.setattr(app_config.settings, "zalo_hotline", "19001234")
    monkeypatch.setattr(app_config.settings, "zalo_webhook_secret", "pytest-webhook-secret-2026")
    monkeypatch.setattr(app_config.settings, "his_api_key", "pytest-his-api-key-2026")
    monkeypatch.setattr(app_config.settings, "google_sheet_webhook_url", "")
    monkeypatch.setattr(app_config.settings, "zns_cost_transaction_vnd", 250)
    monkeypatch.setattr(app_config.settings, "zns_cost_rating_vnd", 220)
    monkeypatch.setattr(app_config.settings, "zns_monthly_budget_vnd", 1_000_000)
    monkeypatch.setattr(app_config.settings, "default_admin_username", "admin")
    monkeypatch.setattr(app_config.settings, "default_admin_password", "Admin@2026")
    monkeypatch.setattr(app_config.settings, "default_cskh_username", "cskh")
    monkeypatch.setattr(app_config.settings, "default_cskh_password", "Cskh@2026")
    monkeypatch.setattr(app_config.settings, "ai_local_timeout_sec", 0.5)

    with TestClient(app_main.app) as test_client:
        yield test_client

    test_engine.dispose()


def _login_and_get_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    token = resp.json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_headers(client: TestClient) -> dict[str, str]:
    """Authenticated Authorization headers for the seeded admin account."""
    return _login_and_get_headers(client, "admin", "Admin@2026")


@pytest.fixture()
def cskh_headers(client: TestClient) -> dict[str, str]:
    """Authenticated Authorization headers for the seeded cskh account."""
    return _login_and_get_headers(client, "cskh", "Cskh@2026")


@pytest.fixture()
def his_headers() -> dict[str, str]:
    """Valid X-HIS-API-Key header for HIS/EMR server-to-server endpoints."""
    return {"X-HIS-API-Key": "pytest-his-api-key-2026"}
