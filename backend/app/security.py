import hashlib
import hmac
import json
import secrets
import string
import time
from urllib.parse import parse_qsl

import bcrypt


class InitDataError(Exception):
    pass


def validate_init_data(init_data: str, bot_token: str, max_age: int) -> dict:
    """Check the Telegram Mini App initData signature and return the parsed fields.

    https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
    """
    if not init_data:
        raise InitDataError("empty")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=False))
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        raise InitDataError("no hash")
    check_string = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, received_hash):
        raise InitDataError("bad signature")
    auth_date = int(pairs.get("auth_date", "0") or 0)
    if max_age and time.time() - auth_date > max_age:
        raise InitDataError("expired")
    if "user" in pairs:
        pairs["user"] = json.loads(pairs["user"])
    return pairs


def sign_init_data(fields: dict, bot_token: str) -> str:
    """Build a valid initData string (used by tests)."""
    from urllib.parse import urlencode

    data = {k: (json.dumps(v) if isinstance(v, dict) else str(v)) for k, v in fields.items()}
    check_string = "\n".join(f"{k}={data[k]}" for k in sorted(data))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(data)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


_ALPHABET = "".join(c for c in string.ascii_letters + string.digits if c not in "0OoIl1")


def generate_password(length: int = 10) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def generate_login() -> str:
    return "ds" + "".join(secrets.choice(string.digits) for _ in range(6))


# --- short-lived signed links to private files ------------------------------------------

FILE_LINK_TTL = 10 * 60


def _file_key() -> bytes:
    from .config import get_settings

    s = get_settings()
    return hashlib.sha256(f"darkspace-files:{s.webhook_secret}:{s.bot_token}".encode()).digest()


def _file_sig(file_id: int, expires: int) -> str:
    return hmac.new(_file_key(), f"{file_id}:{expires}".encode(), hashlib.sha256).hexdigest()[:40]


def signed_file_url(f) -> str:
    """Absolute URL valid for FILE_LINK_TTL seconds, bound to one file."""
    from urllib.parse import quote

    from .config import get_settings

    expires = int(time.time()) + FILE_LINK_TTL
    base = get_settings().public_url.rstrip("/")
    return f"{base}/f/{f.id}/{quote(f.original_name or 'file')}?e={expires}&s={_file_sig(f.id, expires)}"


def verify_file_signature(file_id: int, expires: int, sig: str) -> bool:
    if expires < time.time():
        return False
    return hmac.compare_digest(_file_sig(file_id, expires), sig or "")
