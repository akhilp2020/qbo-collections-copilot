"""Chat API endpoint for copilot interactions."""
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.copilot.service import ChatItem as ServiceChatItem
from app.copilot.service import ChatResponse as ServiceChatResponse
from app.copilot.service_llm import process_chat_message_with_llm
from app.core.logging import get_logger
from app.db.session import get_db
from app.integrations.qbo.oauth import get_or_create_default_tenant

logger = get_logger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])


# Request/Response Models
class ChatRequest(BaseModel):
    """Chat request model."""

    session_id: str = Field(..., description="Session UUID for context tracking")
    message: str = Field(..., min_length=1, description="User message text")
    use_llm: Optional[bool] = Field(
        None,
        description="Optional per-request LLM toggle. true=prefer LLM, false=force deterministic.",
    )
    timezone: Optional[str] = Field(None, description="User timezone (e.g., 'America/Los_Angeles')")

    class Config:
        json_schema_extra = {
            "example": {
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
                "message": "What AR should I chase today?",
                "use_llm": True,
                "timezone": "America/Los_Angeles",
            }
        }


class ChatItem(BaseModel):
    """Chat item for list rendering in UI."""

    type: str
    id: str
    title: str
    subtitle: str
    metadata: dict[str, Any]


class Artifact(BaseModel):
    """Artifact payload for left panel."""

    type: str  # "none", "invoice", "email", "pdf"
    title: str
    payload: dict[str, Any]
    url: Optional[str] = None


class Context(BaseModel):
    """Session context memory."""

    selected_invoice_id: Optional[str]
    selected_customer_id: Optional[str]
    last_invoice_list: list[str]


class ChatResponse(BaseModel):
    """Chat response model."""

    assistant_message: str
    chat_items: list[ChatItem]
    artifact: Artifact
    context: Context
    meta: dict[str, Any] | None = None


def convert_service_response(service_response: ServiceChatResponse) -> ChatResponse:
    """Convert service layer response to API response model.

    Args:
        service_response: Response from copilot service layer

    Returns:
        API ChatResponse model
    """
    # Convert chat items
    chat_items = [
        ChatItem(
            type=item.type,
            id=item.id,
            title=item.title,
            subtitle=item.subtitle,
            metadata=item.metadata,
        )
        for item in service_response.chat_items
    ]

    # Convert artifact
    artifact = Artifact(
        type=service_response.artifact.type,
        title=service_response.artifact.title,
        payload=service_response.artifact.payload,
        url=service_response.artifact.url,
    )

    # Convert context
    context = Context(
        selected_invoice_id=service_response.context.selected_invoice_id,
        selected_customer_id=service_response.context.selected_customer_id,
        last_invoice_list=service_response.context.last_invoice_list,
    )

    return ChatResponse(
        assistant_message=service_response.assistant_message,
        chat_items=chat_items,
        artifact=artifact,
        context=context,
        meta=service_response.meta,
    )


@router.post("/chat")
def chat_endpoint(
    request: ChatRequest,
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Process chat message and return response with artifact and context.

    This endpoint:
    1. Validates session_id format
    2. Routes message to deterministic intent engine
    3. Executes appropriate tool calls (list invoices, open invoice, draft email, show PDF)
    4. Updates session context in database
    5. Returns structured response for UI rendering

    Args:
        request: ChatRequest with session_id and message
        db: Database session (injected)

    Returns:
        ChatResponse with assistant message, chat items, artifact, and context

    Raises:
        400: Invalid session_id format
        500: Internal processing error
    """
    try:
        # Validate session_id is UUID format
        try:
            UUID(request.session_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="session_id must be a valid UUID")

        # Get default tenant
        tenant = get_or_create_default_tenant(db)

        # Process message through LLM-enhanced copilot service
        service_response = process_chat_message_with_llm(
            db=db,
            session_id=request.session_id,
            tenant_id=tenant.id,
            user_message=request.message,
            use_llm=request.use_llm,
        )

        # Convert to API response
        response = convert_service_response(service_response)

        logger.info(
            f"Chat processed successfully",
            extra={
                "session_id": request.session_id,
                "message_length": len(request.message),
                "artifact_type": response.artifact.type,
                "chat_items_count": len(response.chat_items),
                "pipeline": response.meta.get("pipeline") if response.meta else None,
                "router": response.meta.get("router") if response.meta else None,
                "composer": response.meta.get("composer") if response.meta else None,
            },
        )

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to process chat message: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to process chat message: {str(e)}")
