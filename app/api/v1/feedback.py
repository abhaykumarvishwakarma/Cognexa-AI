from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.dependencies import get_db
from app.db.models.user import User
from app.modules.auth.dependencies import get_current_user
from app.modules.feedback.schemas import FeedbackCreate, FeedbackResponse
from app.modules.feedback.service import (
    FeedbackNotFoundError,
    FeedbackService,
    InvalidFeedbackMessageError,
)

router = APIRouter(prefix="/conversations", tags=["Feedback"])


@router.post(
    "/{conversation_id}/messages/{message_id}/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit or update feedback for an assistant message",
)
def submit_feedback(
    conversation_id: UUID,
    message_id: UUID,
    request: FeedbackCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FeedbackResponse:
    service = FeedbackService(db)

    try:
        feedback = service.submit_feedback(
            conversation_id=conversation_id,
            message_id=message_id,
            current_user=current_user,
            rating=request.rating,
            comment=request.comment,
        )
    except FeedbackNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except InvalidFeedbackMessageError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return FeedbackResponse.model_validate(feedback)


@router.get(
    "/{conversation_id}/messages/{message_id}/feedback",
    response_model=FeedbackResponse,
    summary="Get feedback for an assistant message",
)
def get_feedback(
    conversation_id: UUID,
    message_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FeedbackResponse:
    service = FeedbackService(db)

    try:
        feedback = service.get_feedback(
            conversation_id=conversation_id,
            message_id=message_id,
            current_user=current_user,
        )
    except FeedbackNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except InvalidFeedbackMessageError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return FeedbackResponse.model_validate(feedback)
