from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.dependencies import get_db
from app.db.models.user import User
from app.integrations.llm.groq import LLMProviderError
from app.modules.auth.dependencies import get_current_user
from app.modules.generation.schemas import (
    GenerationRequest,
    GenerationResponse,
)
from app.modules.generation.service import (
    NO_EVIDENCE_MESSAGE,
    GenerationService,
    InvalidGeneratedOutputError,
    NoEvidenceFoundError,
)

router = APIRouter(prefix="/generation", tags=["Generation"])


@router.post(
    "/query",
    response_model=GenerationResponse,
    summary="Ask a question about authorized documents",
)
def generate_answer(
    request: GenerationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GenerationResponse:
    """Generate an answer using documents accessible to the authenticated user."""

    service = GenerationService(db)

    try:
        result = service.generate(
            user=current_user,
            question=request.question,
            top_k=request.top_k,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
        )

    except NoEvidenceFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except InvalidGeneratedOutputError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The generated answer contained invalid or unverifiable output.",
        ) from exc

    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The language model service could not generate an answer.",
        ) from exc

    if not result.is_valid:
        if result.invalid_citations:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="The generated answer contained invalid citations.",
            )

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=NO_EVIDENCE_MESSAGE,
        )

    return GenerationResponse(
        answer=result.answer,
        citations=result.citations,
        has_citations=result.has_citations,
    )


