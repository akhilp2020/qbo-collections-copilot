"""QuickBooks OAuth endpoints."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.integrations.qbo.oauth import (
    OAuthError,
    build_authorization_url,
    exchange_code_for_tokens,
    generate_state,
    get_or_create_default_tenant,
    store_tokens,
    validate_state,
)

router = APIRouter(prefix="/api/auth/qbo", tags=["qbo-auth"])


@router.get("/start")
def start_oauth_flow(db: Session = Depends(get_db)) -> RedirectResponse:
    """Start QuickBooks OAuth flow.

    Generates a state token and redirects to Intuit authorization URL.

    Returns:
        Redirect to Intuit OAuth authorization page
    """
    try:
        # Get or create default tenant
        tenant = get_or_create_default_tenant(db)

        # Generate state token
        state = generate_state(db, tenant_id=tenant.id)

        # Build authorization URL
        auth_url = build_authorization_url(state)

        return RedirectResponse(url=auth_url)

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start OAuth flow: {str(e)}")


@router.get("/callback")
async def oauth_callback(
    code: Optional[str] = Query(None, description="Authorization code"),
    state: Optional[str] = Query(None, description="State token"),
    realmId: Optional[str] = Query(None, description="QuickBooks realm ID"),
    error: Optional[str] = Query(None, description="OAuth error code from Intuit"),
    error_description: Optional[str] = Query(None, description="OAuth error description from Intuit"),
    db: Session = Depends(get_db),
) -> dict:
    """Handle OAuth callback from Intuit.

    Validates state, exchanges code for tokens, and stores encrypted tokens.

    Args:
        code: Authorization code (optional - provided by Intuit)
        state: State token for CSRF protection (optional - provided by Intuit)
        realmId: QuickBooks company realm ID (optional - provided by Intuit)
        error: OAuth error code if authorization failed (optional)
        error_description: OAuth error description if authorization failed (optional)
        db: Database session

    Returns:
        JSON with connection status

    Raises:
        HTTPException: 400 if OAuth parameters are missing or Intuit returned an error
    """
    # Check if Intuit returned an OAuth error
    if error:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "intuit_oauth_error",
                "error_code": error,
                "error_description": error_description or "OAuth authorization failed",
            },
        )

    # Check if required OAuth parameters are missing
    if not code or not state or not realmId:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "missing_oauth_params",
                "message": "Use /api/auth/qbo/start to begin OAuth. Intuit will redirect back with code and realmId.",
            },
        )

    try:
        # Validate state token
        validate_state(db, state)

        # Exchange code for tokens
        token_response = await exchange_code_for_tokens(code)

        # Extract tokens from response
        access_token = token_response.get("access_token")
        refresh_token = token_response.get("refresh_token")
        expires_in = token_response.get("expires_in", 3600)

        if not access_token or not refresh_token:
            raise OAuthError("Missing tokens in response")

        # Get or create default tenant
        tenant = get_or_create_default_tenant(db)

        # Store tokens
        connection = store_tokens(
            db=db,
            tenant_id=tenant.id,
            realm_id=realmId,
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=expires_in,
        )

        return {
            "status": "connected",
            "realm_id": connection.realm_id,
            "expires_at": connection.token_expiry.isoformat() if connection.token_expiry else None,
        }

    except OAuthError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"OAuth callback failed: {str(e)}")
