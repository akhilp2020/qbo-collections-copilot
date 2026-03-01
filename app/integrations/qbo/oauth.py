"""QuickBooks OAuth2 flow implementation."""
import base64
import secrets
from datetime import datetime, timedelta
from typing import Dict, Optional
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import OAuthState, QBOConnection, Tenant, generate_uuid
from app.security.crypto import decrypt, encrypt


class OAuthError(Exception):
    """Raised when OAuth flow fails."""

    pass


def generate_state(db: Session, tenant_id: Optional[str] = None, expires_minutes: int = 10) -> str:
    """Generate and store a state token for CSRF protection.

    Args:
        db: Database session
        tenant_id: Optional tenant ID to associate with state
        expires_minutes: Minutes until state expires (default 10)

    Returns:
        Generated state string
    """
    state = secrets.token_urlsafe(32)
    expires_at = datetime.utcnow() + timedelta(minutes=expires_minutes)

    oauth_state = OAuthState(id=generate_uuid(), tenant_id=tenant_id, state=state, expires_at=expires_at)
    db.add(oauth_state)
    db.commit()

    return state


def validate_state(db: Session, state: str) -> bool:
    """Validate state token and mark it as used.

    Args:
        db: Database session
        state: State string to validate

    Returns:
        True if state is valid and not expired

    Raises:
        OAuthError: If state is invalid, expired, or already used
    """
    oauth_state = db.query(OAuthState).filter(OAuthState.state == state).first()

    if not oauth_state:
        raise OAuthError("Invalid state parameter")

    if oauth_state.used_at:
        raise OAuthError("State already used")

    if datetime.utcnow() > oauth_state.expires_at:
        raise OAuthError("State expired")

    # Mark as used
    oauth_state.used_at = datetime.utcnow()
    db.commit()

    return True


def build_authorization_url(state: str) -> str:
    """Build Intuit OAuth2 authorization URL.

    Args:
        state: CSRF state token

    Returns:
        Full authorization URL with query parameters
    """
    params = {
        "client_id": settings.INTUIT_CLIENT_ID,
        "redirect_uri": settings.INTUIT_REDIRECT_URL,
        "response_type": "code",
        "scope": settings.INTUIT_SCOPES,
        "state": state,
    }

    return f"{settings.intuit_auth_url}?{urlencode(params)}"


async def exchange_code_for_tokens(code: str) -> Dict[str, any]:
    """Exchange authorization code for access and refresh tokens.

    Args:
        code: Authorization code from callback

    Returns:
        Dictionary containing token response from Intuit

    Raises:
        OAuthError: If token exchange fails
    """
    # Prepare Basic Auth header
    credentials = f"{settings.INTUIT_CLIENT_ID}:{settings.INTUIT_CLIENT_SECRET}"
    encoded_credentials = base64.b64encode(credentials.encode()).decode()

    headers = {
        "Authorization": f"Basic {encoded_credentials}",
        "Content-Type": "application/x-www-form-urlencoded",
    }

    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.INTUIT_REDIRECT_URL,
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(settings.intuit_token_url, headers=headers, data=data, timeout=30.0)

            if response.status_code != 200:
                error_detail = response.text[:200]
                raise OAuthError(f"Token exchange failed: {error_detail}")

            return response.json()

    except httpx.HTTPError as e:
        raise OAuthError(f"HTTP error during token exchange: {str(e)}")
    except Exception as e:
        raise OAuthError(f"Unexpected error during token exchange: {str(e)}")


async def refresh_access_token(refresh_token: str) -> Dict[str, any]:
    """Refresh access token using refresh token.

    Args:
        refresh_token: OAuth refresh token

    Returns:
        Dictionary containing new token response from Intuit

    Raises:
        OAuthError: If token refresh fails
    """
    # Prepare Basic Auth header
    credentials = f"{settings.INTUIT_CLIENT_ID}:{settings.INTUIT_CLIENT_SECRET}"
    encoded_credentials = base64.b64encode(credentials.encode()).decode()

    headers = {
        "Authorization": f"Basic {encoded_credentials}",
        "Content-Type": "application/x-www-form-urlencoded",
    }

    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(settings.intuit_token_url, headers=headers, data=data, timeout=30.0)

            if response.status_code != 200:
                error_detail = response.text[:200]
                raise OAuthError(f"Token refresh failed: {error_detail}")

            return response.json()

    except httpx.HTTPError as e:
        raise OAuthError(f"HTTP error during token refresh: {str(e)}")
    except Exception as e:
        raise OAuthError(f"Unexpected error during token refresh: {str(e)}")


async def get_valid_access_token(db: Session, tenant_id: str) -> tuple[str, str]:
    """Get a valid access token, refreshing if necessary.

    Args:
        db: Database session
        tenant_id: Tenant ID

    Returns:
        Tuple of (access_token, realm_id)

    Raises:
        OAuthError: If no connection or token refresh fails
    """
    connection = db.query(QBOConnection).filter(QBOConnection.tenant_id == tenant_id).first()

    if not connection or not connection.realm_id:
        raise OAuthError("No QBO connection found. Please connect first.")

    if not connection.encrypted_access_token or not connection.encrypted_refresh_token:
        raise OAuthError("No tokens found. Please reconnect.")

    # Check if token is expired (with 5 minute buffer)
    now = datetime.utcnow()
    buffer = timedelta(minutes=5)

    if connection.token_expiry and now + buffer >= connection.token_expiry:
        # Token expired or about to expire - refresh it
        refresh_token = decrypt(connection.encrypted_refresh_token)

        token_response = await refresh_access_token(refresh_token)

        # Update tokens
        new_access_token = token_response.get("access_token")
        new_refresh_token = token_response.get("refresh_token")
        expires_in = token_response.get("expires_in", 3600)

        if new_access_token and new_refresh_token:
            connection.encrypted_access_token = encrypt(new_access_token)
            connection.encrypted_refresh_token = encrypt(new_refresh_token)
            connection.token_expiry = now + timedelta(seconds=expires_in)
            db.commit()
            db.refresh(connection)

            return (new_access_token, connection.realm_id)
        else:
            raise OAuthError("Token refresh did not return valid tokens")

    # Token is still valid
    access_token = decrypt(connection.encrypted_access_token)
    return (access_token, connection.realm_id)


def get_or_create_default_tenant(db: Session) -> Tenant:
    """Get existing default tenant or create one if none exists.

    Args:
        db: Database session

    Returns:
        Tenant instance
    """
    tenant = db.query(Tenant).first()
    if not tenant:
        tenant = Tenant(id=generate_uuid(), name=settings.TENANT_NAME)
        db.add(tenant)
        db.commit()
        db.refresh(tenant)
    return tenant


def store_tokens(
    db: Session, tenant_id: str, realm_id: str, access_token: str, refresh_token: str, expires_in: int
) -> QBOConnection:
    """Store encrypted tokens in database.

    Args:
        db: Database session
        tenant_id: Tenant ID
        realm_id: QuickBooks realm ID
        access_token: Access token
        refresh_token: Refresh token
        expires_in: Seconds until access token expires

    Returns:
        QBOConnection instance
    """
    # Encrypt tokens
    encrypted_access = encrypt(access_token)
    encrypted_refresh = encrypt(refresh_token)

    # Calculate expiry
    token_expiry = datetime.utcnow() + timedelta(seconds=expires_in)

    # Check if connection exists for tenant
    connection = db.query(QBOConnection).filter(QBOConnection.tenant_id == tenant_id).first()

    if connection:
        # Update existing connection
        connection.realm_id = realm_id
        connection.encrypted_access_token = encrypted_access
        connection.encrypted_refresh_token = encrypted_refresh
        connection.token_expiry = token_expiry
    else:
        # Create new connection
        connection = QBOConnection(
            id=generate_uuid(),
            tenant_id=tenant_id,
            realm_id=realm_id,
            encrypted_access_token=encrypted_access,
            encrypted_refresh_token=encrypted_refresh,
            token_expiry=token_expiry,
        )
        db.add(connection)

    db.commit()
    db.refresh(connection)

    return connection


def get_connection_status(db: Session, tenant_id: str) -> Optional[Dict[str, any]]:
    """Get connection status for tenant.

    Args:
        db: Database session
        tenant_id: Tenant ID

    Returns:
        Dictionary with connection info or None if not connected
    """
    connection = db.query(QBOConnection).filter(QBOConnection.tenant_id == tenant_id).first()

    if not connection or not connection.realm_id:
        return None

    return {
        "connected": True,
        "realm_id": connection.realm_id,
        "expires_at": connection.token_expiry.isoformat() if connection.token_expiry else None,
        "last_connected_at": connection.created_at.isoformat(),
    }


def disconnect(db: Session, tenant_id: str) -> bool:
    """Disconnect QBO connection by clearing tokens.

    Args:
        db: Database session
        tenant_id: Tenant ID

    Returns:
        True if disconnected, False if no connection existed
    """
    connection = db.query(QBOConnection).filter(QBOConnection.tenant_id == tenant_id).first()

    if not connection:
        return False

    # Clear tokens and realm_id
    connection.realm_id = None
    connection.encrypted_access_token = None
    connection.encrypted_refresh_token = None
    connection.token_expiry = None

    db.commit()
    return True
