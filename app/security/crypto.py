"""Encryption and decryption utilities."""
import base64

from cryptography.fernet import Fernet

from app.core.config import settings


class EncryptionError(Exception):
    """Raised when encryption or decryption fails."""

    pass


def _get_fernet() -> Fernet:
    """Get Fernet instance from encryption key."""
    if not settings.APP_ENCRYPTION_KEY:
        raise EncryptionError("APP_ENCRYPTION_KEY is not set")

    if len(settings.APP_ENCRYPTION_KEY) < 32:
        raise EncryptionError("APP_ENCRYPTION_KEY must be at least 32 characters")

    # Derive a valid Fernet key from the encryption key
    # Fernet requires a 32-byte URL-safe base64-encoded key
    key_bytes = settings.APP_ENCRYPTION_KEY.encode()[:32]
    key_bytes = key_bytes.ljust(32, b"\0")  # Pad if needed
    fernet_key = base64.urlsafe_b64encode(key_bytes)

    return Fernet(fernet_key)


def encrypt(plaintext: str) -> str:
    """Encrypt a plaintext string and return base64-encoded ciphertext.

    Args:
        plaintext: The string to encrypt

    Returns:
        Base64-encoded encrypted string

    Raises:
        EncryptionError: If encryption fails
    """
    try:
        fernet = _get_fernet()
        encrypted_bytes = fernet.encrypt(plaintext.encode())
        return base64.b64encode(encrypted_bytes).decode()
    except Exception as e:
        raise EncryptionError(f"Encryption failed: {str(e)}")


def decrypt(ciphertext: str) -> str:
    """Decrypt a base64-encoded ciphertext and return plaintext.

    Args:
        ciphertext: Base64-encoded encrypted string

    Returns:
        Decrypted plaintext string

    Raises:
        EncryptionError: If decryption fails
    """
    try:
        fernet = _get_fernet()
        encrypted_bytes = base64.b64decode(ciphertext.encode())
        decrypted_bytes = fernet.decrypt(encrypted_bytes)
        return decrypted_bytes.decode()
    except Exception as e:
        raise EncryptionError(f"Decryption failed: {str(e)}")
