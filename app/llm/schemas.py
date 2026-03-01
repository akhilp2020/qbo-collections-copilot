"""Pydantic schemas for LLM router and composer outputs."""

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class Intent(str, Enum):
    """Supported intents for chat routing."""

    TOP_AR_TO_CHASE = "TOP_AR_TO_CHASE"
    OVERDUE_INVOICES = "OVERDUE_INVOICES"
    OPEN_INVOICE = "OPEN_INVOICE"
    DRAFT_EMAIL = "DRAFT_EMAIL"
    SHOW_PDF = "SHOW_PDF"
    HELP = "HELP"
    UNKNOWN = "UNKNOWN"


class EmailTone(str, Enum):
    """Email tone options."""

    FRIENDLY = "FRIENDLY"
    FIRM = "FIRM"
    FINAL = "FINAL"


class ArtifactRequest(str, Enum):
    """Requested artifact types."""

    NONE = "none"
    INVOICE = "invoice"
    EMAIL = "email"
    PDF = "pdf"


class RouterParams(BaseModel):
    """Parameters extracted by router."""

    min_days_overdue: Optional[int] = None
    invoice_id: Optional[str] = None
    ordinal: Optional[int] = None
    tone: Optional[EmailTone] = None


class RouterOutput(BaseModel):
    """Output from router LLM."""

    intent: Intent
    params: RouterParams = Field(default_factory=RouterParams)
    artifact_request: ArtifactRequest = ArtifactRequest.NONE


class ArtifactType(str, Enum):
    """Artifact types for composer output."""

    NONE = "none"
    INVOICE = "invoice"
    EMAIL = "email"
    PDF = "pdf"


class ChatItem(BaseModel):
    """Chat item for list display."""

    id: str
    title: str
    subtitle: Optional[str] = None
    details: Optional[dict[str, Any]] = None


class Artifact(BaseModel):
    """Artifact returned in composer output."""

    type: ArtifactType = ArtifactType.NONE
    title: Optional[str] = None
    payload: Optional[dict[str, Any]] = None
    url: Optional[str] = None


class ComposerOutput(BaseModel):
    """Output from composer LLM."""

    assistant_message: str
    chat_items: list[ChatItem] = Field(default_factory=list)
    artifact: Artifact = Field(default_factory=Artifact)
    suggested_prompts: list[str] = Field(default_factory=list)
