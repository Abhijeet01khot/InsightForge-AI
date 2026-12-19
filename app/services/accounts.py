import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from app.models import DatasetOwner, LoginSession


def password_digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=1,
                          maxmem=64 * 1024 * 1024).hex()


def hash_password(password):
    salt = secrets.token_bytes(16)
    return salt.hex() + "." + password_digest(password, salt)


def matches_password(password, stored):
    salt, digest = stored.split(".")
    return hmac.compare_digest(password_digest(password, bytes.fromhex(salt)), digest)


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def open_session(session, account_id):
    token = secrets.token_urlsafe(32)
    session.add(LoginSession(token_hash=token_digest(token), account_id=account_id,
                             expires_at=utc_now() + timedelta(hours=12)))
    return token


def authenticated_account(session, request):
    token = request.cookies.get("insightforge_session")
    login = session.get(LoginSession, token_digest(token)) if token else None
    if login is None or login.expires_at <= utc_now():
        raise HTTPException(401, "Sign in to use the workspace.")
    return login.account_id


def require_owner(session, dataset_id, account_id):
    owner = session.get(DatasetOwner, dataset_id)
    if owner is None or owner.account_id != account_id:
        raise HTTPException(404, "Dataset not found.")
