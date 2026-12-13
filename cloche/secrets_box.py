"""Chiffrement des données sensibles (jetons Pronote, liens iCal).

AES-256-GCM. La clé est un fichier à part (data/secret.key) : une copie de
la base seule ne suffit pas à lire les jetons Pronote.
"""
import hashlib
import os
import secrets
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class SecretBox:
    def __init__(self, key: bytes):
        if len(key) != 32:
            raise ValueError("la clé doit faire 32 octets")
        self._aead = AESGCM(key)

    @classmethod
    def from_file(cls, path: Path):
        """Lit la clé, ou la crée (droits 600) au premier lancement."""
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(secrets.token_bytes(32))
        return cls(path.read_bytes())

    def seal(self, data: bytes, context: str) -> bytes:
        nonce = secrets.token_bytes(12)
        return nonce + self._aead.encrypt(nonce, data, context.encode())

    def open(self, blob: bytes, context: str) -> bytes:
        return self._aead.decrypt(blob[:12], blob[12:], context.encode())


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
