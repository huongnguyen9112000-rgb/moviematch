"""Tai khoan nguoi dung: bam mat khau, cookie phien, gioi han dang nhap sai.

Chi dung thu vien chuan cua Python nen khong can them package nao.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from collections import defaultdict, deque
from urllib.parse import parse_qs

COOKIE = "mm_session"
SESSION_SECONDS = 14 * 24 * 3600
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.]{3,30}$")

# Khoa ky cookie: nen dat bien moi truong SECRET_KEY tren Render
_SECRET = (
    os.getenv("SECRET_KEY")
    or hashlib.sha256(("moviematch:" + os.getenv("DATABASE_URL", "dev")).encode()).hexdigest()
).encode()


# ---------- mat khau ----------
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        salt, expected = base64.b64decode(salt_b64), base64.b64decode(digest_b64)
        digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(digest, expected)
    except (ValueError, TypeError):
        return False


# ---------- cookie phien (ky bang HMAC) ----------
def _sign(payload: str) -> str:
    return hmac.new(_SECRET, payload.encode(), hashlib.sha256).hexdigest()


def make_session(user_id: int, username: str) -> str:
    body = json.dumps({"id": user_id, "u": username, "exp": int(time.time()) + SESSION_SECONDS})
    payload = base64.urlsafe_b64encode(body.encode()).decode()
    return payload + "." + _sign(payload)


def read_session(cookie: str | None):
    """Tra ve {'id', 'name'} hoac None neu cookie sai/het han."""
    if not cookie or "." not in cookie:
        return None
    payload, signature = cookie.rsplit(".", 1)
    if not hmac.compare_digest(signature, _sign(payload)):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(payload.encode()))
        if data["exp"] < time.time():
            return None
        return {"id": int(data["id"]), "name": str(data["u"])}
    except (ValueError, KeyError, TypeError):
        return None


# ---------- kiem tra du lieu ----------
def parse_form(body: bytes) -> dict[str, str]:
    parsed = parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True, max_num_fields=20)
    return {key: values[0] for key, values in parsed.items()}


def validate_registration(username: str, password: str, confirm: str) -> str:
    if not USERNAME_RE.match(username):
        return "Tên đăng nhập gồm 3–30 ký tự: chữ không dấu, số, dấu _ hoặc dấu chấm."
    if len(password) < 8:
        return "Mật khẩu cần ít nhất 8 ký tự."
    if len(password) > 128:
        return "Mật khẩu tối đa 128 ký tự."
    if password != confirm:
        return "Hai mật khẩu không giống nhau."
    return ""


def safe_next(target: str) -> str:
    """Chi cho phep chuyen huong ve trang trong web nay."""
    if target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return "/"


# ---------- gioi han dang nhap sai ----------
_FAILS: dict[str, deque] = defaultdict(deque)
WINDOW, MAX_FAILS = 300, 6


def too_many_attempts(key: str) -> bool:
    now, attempts = time.time(), _FAILS[key]
    while attempts and attempts[0] < now - WINDOW:
        attempts.popleft()
    return len(attempts) >= MAX_FAILS


def record_failure(key: str) -> None:
    _FAILS[key].append(time.time())


def clear_failures(key: str) -> None:
    _FAILS.pop(key, None)
