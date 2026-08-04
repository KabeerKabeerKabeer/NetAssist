import hashlib
import hmac
import json
import base64
import os
import secrets
import sqlite3
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from core.config import settings

# JWT Secret Key from config or default fallback
JWT_SECRET_KEY = getattr(settings, "jwtSecretKey", "netsol_hybrid_intelligence_jwt_secret_key_2026")

# Fast in-memory session cache for sub-millisecond access
SESSION_CACHE: Dict[str, Dict[str, Any]] = {}

# =====================================================================
# 1. Password Hashing (PBKDF2-HMAC-SHA256)
# =====================================================================

def hash_password(password: str) -> str:
    """Hashes a password using PBKDF2 HMAC SHA256 with a random 16-byte salt."""
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
    return salt.hex() + "." + key.hex()

def verify_password(password: str, stored_hash: str) -> bool:
    """Verifies a password against a stored salt.key hash string."""
    try:
        salt_hex, key_hex = stored_hash.split('.')
        salt = bytes.fromhex(salt_hex)
        expected_key = bytes.fromhex(key_hex)
        computed_key = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
        return secrets.compare_digest(expected_key, computed_key)
    except Exception:
        return False

# =====================================================================
# 2. Cryptographic JWT Engine (RFC 7519 HMAC-SHA256)
# =====================================================================

def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode('utf-8').rstrip('=')

def _b64url_decode(data: str) -> bytes:
    padding = '=' * (4 - (len(data) % 4))
    return base64.urlsafe_b64decode(data + padding)

def create_jwt_token(user_id: int, username: str, role: str, expiration_days: int = 7) -> str:
    """Creates a cryptographically signed HMAC-SHA256 JWT Token."""
    now = datetime.utcnow()
    expires_at = now + timedelta(days=expiration_days)

    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": username,
        "userId": user_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp())
    }

    header_b64 = _b64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))

    signing_input = f"{header_b64}.{payload_b64}".encode('utf-8')
    signature = hmac.new(JWT_SECRET_KEY.encode('utf-8'), signing_input, hashlib.sha256).digest()
    sig_b64 = _b64url_encode(signature)

    token = f"{header_b64}.{payload_b64}.{sig_b64}"

    # Also store in fast cache & DB for session tracking
    SESSION_CACHE[token] = {
        "userId": user_id,
        "username": username,
        "role": role,
        "expiresAt": expires_at
    }

    return token

def decode_jwt_token(token: str) -> Optional[Dict[str, Any]]:
    """Decodes and verifies a HMAC-SHA256 JWT Token."""
    if not token or token.count('.') != 2:
        return None

    try:
        parts = token.split('.')
        header_b64, payload_b64, sig_b64 = parts[0], parts[1], parts[2]

        signing_input = f"{header_b64}.{payload_b64}".encode('utf-8')
        expected_sig = hmac.new(JWT_SECRET_KEY.encode('utf-8'), signing_input, hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)

        if not secrets.compare_digest(expected_sig, provided_sig):
            return None

        payload_bytes = _b64url_decode(payload_b64)
        payload = json.loads(payload_bytes.decode('utf-8'))

        exp = payload.get('exp')
        if exp and datetime.utcnow().timestamp() > exp:
            return None

        return payload
    except Exception:
        return None

def create_session(user_id: int, username: str, role: str, db_connection: Optional[sqlite3.Connection] = None, expiration_days: int = 7) -> str:
    """Issues a signed JWT token and persists to UserSessions for backwards compatibility."""
    token = create_jwt_token(user_id, username, role, expiration_days)
    expires_at = datetime.utcnow() + timedelta(days=expiration_days)
    expires_at_str = expires_at.strftime("%Y-%m-%d %H:%M:%S")

    should_close = False
    if db_connection is None:
        from core.database import getWriteConnection
        db_connection = getWriteConnection()
        should_close = True

    try:
        db_cursor = db_connection.cursor()
        db_cursor.execute("""
            INSERT OR REPLACE INTO UserSessions (sessionToken, userId, username, role, expiresAt)
            VALUES (?, ?, ?, ?, ?)
        """, (token, user_id, username, role, expires_at_str))
        db_connection.commit()
    except Exception as err:
        print(f"[Session DB Error] {err}")
    finally:
        if should_close:
            db_connection.close()

    return token

def validate_session(session_token: str) -> Optional[Dict[str, Any]]:
    """Validates token using JWT cryptographic signature verification first, then fast memory cache."""
    if not session_token:
        return None

    # 1. Verify cryptographic JWT signature
    jwt_payload = decode_jwt_token(session_token)
    if jwt_payload:
        return {
            "userId": jwt_payload.get("userId"),
            "username": jwt_payload.get("sub"),
            "role": jwt_payload.get("role"),
            "expiresAt": datetime.fromtimestamp(jwt_payload.get("exp", 0))
        }

    # 2. Fallback: check memory cache
    if session_token in SESSION_CACHE:
        session_data = SESSION_CACHE[session_token]
        if datetime.utcnow() < session_data["expiresAt"]:
            return session_data
        else:
            del SESSION_CACHE[session_token]

    return None

def revoke_session(session_token: str) -> bool:
    """Revokes active token from memory cache and SQLite."""
    if session_token in SESSION_CACHE:
        del SESSION_CACHE[session_token]

    try:
        from core.database import getWriteConnection
        db_conn = getWriteConnection()
        db_cursor = db_conn.cursor()
        db_cursor.execute("DELETE FROM UserSessions WHERE sessionToken = ?", (session_token,))
        db_conn.commit()
        db_conn.close()
        return True
    except Exception as err:
        print(f"[Session Revocation Error] {err}")
        return False

def seed_default_users(db_cursor: sqlite3.Cursor):
    """Seeds initial Admin and User accounts if the Users table is empty."""
    db_cursor.execute("SELECT COUNT(*) FROM Users")
    user_count = db_cursor.fetchone()[0]

    if user_count == 0:
        print("[AUTH SEED] Seeding default Administrator and Employee accounts...")
        admin_hash = hash_password("admin123")
        user_hash = hash_password("user123")

        db_cursor.execute("""
            INSERT INTO Users (username, passwordHash, role)
            VALUES (?, ?, ?)
        """, ("admin", admin_hash, "admin"))

        db_cursor.execute("""
            INSERT INTO Users (username, passwordHash, role)
            VALUES (?, ?, ?)
        """, ("user", user_hash, "user"))

        print("[AUTH SEED] Created default accounts:")
        print("  - Admin: 'admin' / 'admin123' (role: admin)")
        print("  - User:  'user' / 'user123' (role: user)")
