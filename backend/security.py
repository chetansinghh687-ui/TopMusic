"""TopMusic Backend — Security, Password Hashing, JWT (HS256), and Rate Limiting."""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections import defaultdict, deque
from typing import Any, Dict, Optional, Tuple

JWT_SECRET = os.environ.get("TOPMUSIC_JWT_SECRET", "topmusic-dev-secret-change-in-prod-2026")
WEBHOOK_SECRET = os.environ.get("TOPMUSIC_WEBHOOK_SECRET", "topmusic-webhook-secret-change-in-prod")
ACCESS_TTL_SEC = int(os.environ.get("TOPMUSIC_ACCESS_TTL_SEC", "900"))       # 15 min
REFRESH_TTL_SEC = int(os.environ.get("TOPMUSIC_REFRESH_TTL_SEC", "2592000")) # 30 days
RATE_LIMIT_PER_MIN = int(os.environ.get("TOPMUSIC_RATE_LIMIT_PER_MIN", "120"))


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode(data + pad)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256$120000${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt, hex_dk = stored.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iters))
        return hmac.compare_digest(dk.hex(), hex_dk)
    except Exception:
        return False


def create_jwt(payload: Dict[str, Any], ttl_sec: int = ACCESS_TTL_SEC) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    now = int(time.time())
    body = {**payload, "iat": now, "exp": now + ttl_sec, "jti": secrets.token_hex(8)}
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(JWT_SECRET.encode("utf-8"), f"{h_b64}.{p_b64}".encode("utf-8"), hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"


def verify_jwt(token: str) -> Optional[Dict[str, Any]]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        h_b64, p_b64, s_b64 = parts
        expected = hmac.new(
            JWT_SECRET.encode("utf-8"), f"{h_b64}.{p_b64}".encode("utf-8"), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(_b64url_encode(expected), s_b64):
            return None
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def verify_webhook_signature(raw_body: bytes, signature_header: str) -> bool:
    expected = hmac.new(WEBHOOK_SECRET.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, (signature_header or "").strip())


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int = RATE_LIMIT_PER_MIN, window_sec: int = 60):
        self.max_requests = max_requests
        self.window_sec = window_sec
        self._hits: Dict[str, deque] = defaultdict(deque)

    def allow(self, key: str) -> Tuple[bool, int]:
        now = time.time()
        q = self._hits[key]
        cutoff = now - self.window_sec
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            retry_after = max(1, int(self.window_sec - (now - q[0])))
            return False, retry_after
        q.append(now)
        return True, 0
