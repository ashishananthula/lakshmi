"""Centralised secrets: one master key -> purpose-specific keys via HKDF.

Master key source (first match): env ASTRA_MASTER_KEY (base64, 32 bytes) -> file <data_dir>/secrets/master.key
(created on first run with 32 random bytes, outside the OneDrive project folder, never logged or returned by the API).
Derived keys: 'jwt' (HS256 signing), 'fields' (Fernet encryption of MFA secrets and broker credentials).
"""
import base64, os, secrets as pysecrets
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import core


def _key_file():
    return core.data_dir() / "secrets" / "master.key"


@lru_cache(maxsize=1)
def master_key() -> bytes:
    env = os.environ.get("ASTRA_MASTER_KEY")
    if env:
        k = base64.b64decode(env)
        if len(k) < 32:
            raise RuntimeError("ASTRA_MASTER_KEY must decode to at least 32 bytes")
        return k
    f = _key_file()
    if not f.exists():
        f.write_bytes(base64.b64encode(pysecrets.token_bytes(32)))
        try:
            os.chmod(f, 0o600)
        except OSError:
            pass
    return base64.b64decode(f.read_bytes())


def derive(purpose: str, length: int = 32) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=b"astraquant-v1", info=purpose.encode()).derive(master_key())


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(derive("fields")))


def encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as e:
        raise RuntimeError("cannot decrypt field (wrong master key?)") from e


def mask(secret: str) -> str:
    s = secret or ""
    return ("*" * 8) + s[-4:] if len(s) > 8 else "*" * 8


def reset_cache():
    master_key.cache_clear(); _fernet.cache_clear()
