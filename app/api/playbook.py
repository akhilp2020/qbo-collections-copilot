"""Playbook API endpoints for managing LLM prompts."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.crud import get_or_create_playbook, update_playbook
from app.db.session import get_db
from app.integrations.qbo.oauth import get_or_create_default_tenant

router = APIRouter(prefix="/api/playbook", tags=["playbook"])


class PlaybookResponse(BaseModel):
    """Playbook response model."""

    system_prompt: str
    router_prompt: str
    composer_prompt: str
    tone_prefs_json: Optional[str] = None
    updated_at: str


class PlaybookUpdateRequest(BaseModel):
    """Playbook update request model."""

    system_prompt: Optional[str] = Field(None, min_length=10, max_length=10000)
    router_prompt: Optional[str] = Field(None, min_length=10, max_length=10000)
    composer_prompt: Optional[str] = Field(None, min_length=10, max_length=10000)
    tone_prefs_json: Optional[str] = Field(None, max_length=5000)


@router.get("")
def get_playbook(db: Session = Depends(get_db)) -> PlaybookResponse:
    """
    Get current playbook for tenant.

    Returns default playbook if none exists.
    Protected by API_KEY middleware.
    """
    # Get or create default tenant
    tenant = get_or_create_default_tenant(db)

    # Get or create playbook with defaults
    playbook = get_or_create_playbook(db, tenant.id)

    return PlaybookResponse(
        system_prompt=playbook.system_prompt,
        router_prompt=playbook.router_prompt,
        composer_prompt=playbook.composer_prompt,
        tone_prefs_json=playbook.tone_prefs_json,
        updated_at=playbook.updated_at.isoformat(),
    )


@router.put("")
def update_playbook_endpoint(
    request: PlaybookUpdateRequest,
    db: Session = Depends(get_db),
) -> PlaybookResponse:
    """
    Update playbook for tenant.

    Accepts partial updates - only provided fields are updated.
    Protected by API_KEY middleware.
    """
    # Get or create default tenant
    tenant = get_or_create_default_tenant(db)

    # Ensure playbook exists first
    playbook = get_or_create_playbook(db, tenant.id)

    try:
        # Update playbook
        updated = update_playbook(
            db=db,
            tenant_id=tenant.id,
            system_prompt=request.system_prompt,
            router_prompt=request.router_prompt,
            composer_prompt=request.composer_prompt,
            tone_prefs_json=request.tone_prefs_json,
        )

        return PlaybookResponse(
            system_prompt=updated.system_prompt,
            router_prompt=updated.router_prompt,
            composer_prompt=updated.composer_prompt,
            tone_prefs_json=updated.tone_prefs_json,
            updated_at=updated.updated_at.isoformat(),
        )

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update playbook: {str(e)}")


@router.post("/reset")
def reset_playbook_endpoint(db: Session = Depends(get_db)) -> PlaybookResponse:
    """
    Reset playbook to defaults for tenant.

    Deletes the tenant_playbook row and returns default prompts.
    Protected by API_KEY middleware.
    """
    from app.db.crud import get_default_playbook_prompts
    from app.db.models import TenantPlaybook

    # Get or create default tenant
    tenant = get_or_create_default_tenant(db)

    # Delete existing playbook row if it exists
    existing = db.query(TenantPlaybook).filter(TenantPlaybook.tenant_id == tenant.id).first()
    if existing:
        db.delete(existing)
        db.commit()

    # Get defaults
    defaults = get_default_playbook_prompts()

    # Return defaults with current timestamp
    from datetime import datetime

    return PlaybookResponse(
        system_prompt=defaults["system_prompt"],
        router_prompt=defaults["router_prompt"],
        composer_prompt=defaults["composer_prompt"],
        tone_prefs_json=defaults["tone_prefs_json"],
        updated_at=datetime.utcnow().isoformat(),
    )
