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
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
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
    if not stored:  # tai khoan Google/Facebook khong co mat khau
        return False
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
    return validate_password(password, confirm)


def validate_password(password: str, confirm: str) -> str:
    if len(password) < 8:
        return "Mật khẩu cần ít nhất 8 ký tự."
    if len(password) > 128:
        return "Mật khẩu tối đa 128 ký tự."
    if password != confirm:
        return "Hai mật khẩu không giống nhau."
    return ""


def clean_display_name(name: str) -> str:
    """Bo ky tu dieu khien va khoang trang thua; '' neu khong hop le."""
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C")
    name = " ".join(name.split())
    return name if 1 <= len(name) <= 40 else ""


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


_HITS: dict[str, deque] = defaultdict(deque)


def rate_limited(key: str, limit: int, window: int = 300) -> bool:
    """True neu key da vuot qua limit lan trong window giay (tinh ca lan nay)."""
    now, hits = time.time(), _HITS[key]
    while hits and hits[0] < now - window:
        hits.popleft()
    if len(hits) >= limit:
        return True
    hits.append(now)
    if len(_HITS) > 20000:  # tranh phinh bo nho
        _HITS.clear()
    return False


# ---------- dang nhap bang Google / Facebook ----------
PROVIDERS = {
    "google": {
        "label": "Google",
        "id_env": "GOOGLE_CLIENT_ID",
        "secret_env": "GOOGLE_CLIENT_SECRET",
        "authorize": "https://accounts.google.com/o/oauth2/v2/auth",
        "scope": "openid profile",
        "token": "https://oauth2.googleapis.com/token",
        "userinfo": "https://openidconnect.googleapis.com/v1/userinfo",
    },
    "facebook": {
        "label": "Facebook",
        "id_env": "FACEBOOK_APP_ID",
        "secret_env": "FACEBOOK_APP_SECRET",
        "authorize": "https://www.facebook.com/dialog/oauth",
        "scope": "public_profile",
        "token": "https://graph.facebook.com/oauth/access_token",
        "userinfo": "https://graph.facebook.com/me?fields=id,name",
    },
}


class OAuthError(Exception):
    pass


def enabled_providers() -> list[tuple[str, str]]:
    """[(khoa, ten)] cua cac dich vu da cau hinh du ID va secret."""
    return [
        (key, cfg["label"])
        for key, cfg in PROVIDERS.items()
        if os.getenv(cfg["id_env"]) and os.getenv(cfg["secret_env"])
    ]


def authorize_url(provider: str, redirect_uri: str, state: str) -> str:
    cfg = PROVIDERS[provider]
    query = urllib.parse.urlencode({
        "client_id": os.environ[cfg["id_env"]],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": cfg["scope"],
        "state": state,
    })
    return f'{cfg["authorize"]}?{query}'


def _request(url: str, data: dict | None = None, token: str | None = None) -> dict:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    try:
        request = urllib.request.Request(url, data=body, headers=headers)
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)
    except (urllib.error.URLError, ValueError, OSError) as error:
        raise OAuthError(str(error)) from error


def fetch_profile(provider: str, code: str, redirect_uri: str) -> tuple[str, str]:
    """Doi code lay (ma nguoi dung cua nha cung cap, ten hien thi). Chay blocking."""
    cfg = PROVIDERS[provider]
    token = _request(cfg["token"], {
        "code": code,
        "client_id": os.environ[cfg["id_env"]],
        "client_secret": os.environ[cfg["secret_env"]],
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }).get("access_token")
    if not token:
        raise OAuthError("Khong nhan duoc access token")
    info = _request(cfg["userinfo"], token=token)
    provider_id = str(info.get("sub") or info.get("id") or "")
    if not provider_id:
        raise OAuthError("Khong lay duoc thong tin tai khoan")
    return provider_id, str(info.get("name") or "").strip()[:40]


def username_base(name: str, provider: str) -> str:
    """'Nguyễn Văn A' -> 'NguyenVanA' (chi giu chu khong dau, so, _ va .)."""
    ascii_name = unicodedata.normalize("NFKD", name.replace("đ", "d").replace("Đ", "D"))
    ascii_name = "".join(c for c in ascii_name if not unicodedata.combining(c))
    base = re.sub(r"[^A-Za-z0-9_.]", "", ascii_name)[:24]
    return base if len(base) >= 3 else provider + str(secrets.randbelow(10**6))
