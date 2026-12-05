"""
BRANCH: security
HMAC-SHA256 request signing guard + AES-256-GCM payload encryption.
"""
import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Dict

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

DEFAULT_APP_SECRET = "500b3e949f7312d7ab5b72b5f71b4e00f3002da9bf95335daf3c92dc47702785"


def get_app_secret() -> str:
    return (os.getenv("APP_SIGNING_SECRET") or DEFAULT_APP_SECRET).strip()


def _aes_key() -> bytes:
    return hashlib.sha256(get_app_secret().encode("utf-8")).digest()


def verify_signature(method: str, path: str, ts_header: str, sig_header: str) -> bool:
    if not ts_header or not sig_header:
        return False
    try:
        ts = int(ts_header)
    except ValueError:
        return False
    if abs(int(time.time()) - ts) > 180:
        return False
    msg = f"{method.upper()}:{path}:{ts}".encode("utf-8")
    expected = hmac.new(get_app_secret().encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig_header.strip().lower())


def encrypt_json(data: Dict[str, Any]) -> Dict[str, str]:
    raw = json.dumps(data, separators=(",", ":")).encode("utf-8")
    nonce = os.urandom(12)
    ct = AESGCM(_aes_key()).encrypt(nonce, raw, None)
    return {"enc": base64.b64encode(nonce + ct).decode("ascii")}
