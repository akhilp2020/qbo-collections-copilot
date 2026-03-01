"""Tests for encryption/decryption functionality."""
import pytest

from app.core.config import settings
from app.security.crypto import EncryptionError, decrypt, encrypt


def test_encrypt_decrypt_roundtrip():
    """Test encryption and decryption round trip."""
    # Ensure encryption key is set for testing
    original_key = settings.APP_ENCRYPTION_KEY
    try:
        settings.APP_ENCRYPTION_KEY = "test-encryption-key-32-chars-min-123456"

        plaintext = "my-secret-access-token-12345"
        encrypted = encrypt(plaintext)

        # Encrypted should be different from plaintext
        assert encrypted != plaintext
        assert len(encrypted) > 0

        # Decrypt should return original
        decrypted = decrypt(encrypted)
        assert decrypted == plaintext

    finally:
        settings.APP_ENCRYPTION_KEY = original_key


def test_encrypt_different_outputs():
    """Test that encrypting the same plaintext produces different outputs (due to nonce)."""
    original_key = settings.APP_ENCRYPTION_KEY
    try:
        settings.APP_ENCRYPTION_KEY = "test-encryption-key-32-chars-min-123456"

        plaintext = "my-secret-token"
        encrypted1 = encrypt(plaintext)
        encrypted2 = encrypt(plaintext)

        # Should produce different ciphertexts due to random nonce
        assert encrypted1 != encrypted2

        # But both should decrypt to the same plaintext
        assert decrypt(encrypted1) == plaintext
        assert decrypt(encrypted2) == plaintext

    finally:
        settings.APP_ENCRYPTION_KEY = original_key


def test_decrypt_with_wrong_ciphertext():
    """Test decryption with invalid ciphertext."""
    original_key = settings.APP_ENCRYPTION_KEY
    try:
        settings.APP_ENCRYPTION_KEY = "test-encryption-key-32-chars-min-123456"

        with pytest.raises(EncryptionError):
            decrypt("invalid-ciphertext-that-wont-decode")

    finally:
        settings.APP_ENCRYPTION_KEY = original_key


def test_encrypt_without_key():
    """Test encryption fails when key is not set."""
    original_key = settings.APP_ENCRYPTION_KEY
    try:
        settings.APP_ENCRYPTION_KEY = ""

        with pytest.raises(EncryptionError, match="APP_ENCRYPTION_KEY is not set"):
            encrypt("test")

    finally:
        settings.APP_ENCRYPTION_KEY = original_key


def test_encrypt_with_short_key():
    """Test encryption fails when key is too short."""
    original_key = settings.APP_ENCRYPTION_KEY
    try:
        settings.APP_ENCRYPTION_KEY = "short"

        with pytest.raises(EncryptionError, match="at least 32 characters"):
            encrypt("test")

    finally:
        settings.APP_ENCRYPTION_KEY = original_key


def test_encrypt_empty_string():
    """Test encrypting empty string."""
    original_key = settings.APP_ENCRYPTION_KEY
    try:
        settings.APP_ENCRYPTION_KEY = "test-encryption-key-32-chars-min-123456"

        encrypted = encrypt("")
        decrypted = decrypt(encrypted)
        assert decrypted == ""

    finally:
        settings.APP_ENCRYPTION_KEY = original_key


def test_encrypt_unicode():
    """Test encrypting unicode characters."""
    original_key = settings.APP_ENCRYPTION_KEY
    try:
        settings.APP_ENCRYPTION_KEY = "test-encryption-key-32-chars-min-123456"

        plaintext = "Test 🔐 encryption with émojis and spëcial chars"
        encrypted = encrypt(plaintext)
        decrypted = decrypt(encrypted)
        assert decrypted == plaintext

    finally:
        settings.APP_ENCRYPTION_KEY = original_key
