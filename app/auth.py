"""Authentication, password hashing (PBKDF2-SHA256), HMAC tokens, HIS API key & Zalo webhook signatures."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User

_PBKDF2_ITERATIONS = 120_000


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        _PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${derived}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        algo, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
    except ValueError:
        return False

    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return hmac.compare_digest(derived, expected_hex)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def create_access_token(user: User, ttl_seconds: int = 86_400) -> str:
    """Create an HMAC-SHA256 signed session token with expiration."""
    now_ts = int(time.time())
    payload = {
        "uid": user.id,
        "sub": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "iat": now_ts,
        "exp": now_ts + ttl_seconds,
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    sig = hmac.new(
        settings.app_secret_key.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate an HMAC-SHA256 signed session token."""
    if "." not in token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token không hợp lệ")
    payload_b64, sig_b64 = token.split(".", 1)
    expected_sig = hmac.new(
        settings.app_secret_key.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    try:
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(actual_sig, expected_sig):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Chữ ký token không hợp lệ")
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token bị lỗi định dạng") from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Phiên đăng nhập đã hết hạn")
    return payload


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency returning the authenticated User from Bearer token."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Thiếu Bearer token xác thực")
    token = authorization[7:].strip()
    payload = decode_access_token(token)
    user = db.get(User, int(payload["uid"]))
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Tài khoản không tồn tại hoặc đã bị khóa")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    """FastAPI dependency requiring admin role."""
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Yêu cầu quyền quản trị viên (admin)")
    return user


def verify_his_api_key(x_his_api_key: str | None = Header(default=None, alias="X-HIS-API-Key")) -> str:
    """Authenticate HIS/EMR server-to-server calls via X-HIS-API-Key header."""
    if not x_his_api_key or not settings.his_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Thiếu hoặc sai X-HIS-API-Key")
    if not hmac.compare_digest(x_his_api_key.strip(), settings.his_api_key):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="X-HIS-API-Key không hợp lệ")
    return "his_api"


def verify_zalo_webhook_signature(
    raw_body: bytes,
    signature_header: str | None,
    payload: dict[str, Any] | None = None,
) -> bool:
    """Verify Zalo Webhook signature using HMAC-SHA256 or Zalo OA standard MAC."""
    secret = settings.zalo_webhook_secret
    if not secret or not signature_header:
        return False

    sig = signature_header.strip()
    for prefix in ("mac=", "sha256=", "MAC=", "SHA256="):
        if sig.startswith(prefix):
            sig = sig[len(prefix):].strip()
            break
    sig_lower = sig.lower()

    # 1) Direct HMAC-SHA256(secret, raw_body)
    expected_hmac = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest().lower()
    if hmac.compare_digest(sig_lower, expected_hmac):
        return True

    # 2) Zalo OA v3/v4 MAC format: sha256(app_id + raw_body + timestamp + secret)
    if payload is not None:
        app_id = str(payload.get("app_id") or settings.zalo_app_id or "")
        timestamp = str(payload.get("timestamp") or "")
        if app_id and timestamp:
            raw_str = raw_body.decode("utf-8", errors="ignore")
            zalo_mac = hashlib.sha256(f"{app_id}{raw_str}{timestamp}{secret}".encode("utf-8")).hexdigest().lower()
            if hmac.compare_digest(sig_lower, zalo_mac):
                return True

    return False
