"""CIN protection (Fernet encryption at rest, masked output).

Authentication and authorisation live in app/core/auth.py.
"""
import base64
import hashlib

from cryptography.fernet import Fernet

from app.core.config import get_settings


# ---- CIN handling -----------------------------------------------------------------

def _fernet() -> Fernet:
    s = get_settings()
    if s.cin_encryption_key:
        return Fernet(s.cin_encryption_key.encode())
    derived = hashlib.sha256(("cin:" + s.secret_key).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_cin(cin: str) -> str:
    return _fernet().encrypt(cin.encode()).decode()


def decrypt_cin(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def mask_cin(last4: str) -> str:
    return f"****{last4}"
