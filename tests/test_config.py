"""Tests for configuration validation."""

import pytest
from pydantic import ValidationError


def test_intuit_scopes_validation():
    """Test that INTUIT_SCOPES cannot be empty."""
    from app.core.config import Settings

    # Valid scopes
    settings = Settings(INTUIT_SCOPES="com.intuit.quickbooks.accounting")
    assert settings.INTUIT_SCOPES == "com.intuit.quickbooks.accounting"

    # Empty scopes should raise validation error
    with pytest.raises(ValidationError) as exc_info:
        Settings(INTUIT_SCOPES="")

    assert "INTUIT_SCOPES" in str(exc_info.value)


def test_encryption_key_validation_missing(capsys):
    """Test that missing encryption key fails validation."""
    from app.core.config import Settings

    settings = Settings(APP_ENCRYPTION_KEY="")

    # Should exit with status 1
    with pytest.raises(SystemExit) as exc_info:
        settings.validate_encryption_key()

    assert exc_info.value.code == 1

    # Check error message
    captured = capsys.readouterr()
    assert "APP_ENCRYPTION_KEY is required" in captured.err
    assert "not set" in captured.err


def test_encryption_key_validation_too_short(capsys):
    """Test that short encryption key fails validation."""
    from app.core.config import Settings

    settings = Settings(APP_ENCRYPTION_KEY="too-short")

    with pytest.raises(SystemExit) as exc_info:
        settings.validate_encryption_key()

    assert exc_info.value.code == 1

    captured = capsys.readouterr()
    assert "at least 32 characters" in captured.err


def test_encryption_key_validation_success():
    """Test that valid encryption key passes validation."""
    from app.core.config import Settings

    settings = Settings(APP_ENCRYPTION_KEY="this-is-a-valid-key-with-32-plus-characters")

    # Should not raise
    settings.validate_encryption_key()


def test_default_qbo_settings():
    """Test default QBO reliability settings."""
    from app.core.config import Settings

    settings = Settings()

    assert settings.QBO_CONNECT_TIMEOUT == 5
    assert settings.QBO_READ_TIMEOUT == 30
    assert settings.QBO_MAX_RETRIES == 3
    assert settings.QBO_CIRCUIT_BREAKER_THRESHOLD == 5
    assert settings.QBO_CIRCUIT_BREAKER_TIMEOUT == 60


def test_api_key_optional(monkeypatch):
    """Test that API_KEY is optional."""
    from app.core.config import Settings

    # Set API_KEY to empty (override .env file)
    monkeypatch.setenv("API_KEY", "")

    settings = Settings()
    assert settings.API_KEY == ""

    settings_with_key = Settings(API_KEY="my-secret-key")
    assert settings_with_key.API_KEY == "my-secret-key"
