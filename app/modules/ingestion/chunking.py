import re
from dataclasses import dataclass
from uuid import UUID

import tiktoken

from app.modules.ingestion.extractors import CONTENT_TYPE_EXTRACTORS

CHUNK_SIZE = 500
CHUNK_OVERLAP = 75
TOKENIZER_NAME = "cl100k_base"

PDF_CONTENT_TYPE = "application/pdf"

PAGE_MARKER_PATTERN = re.compile(
    r"(?m)^\[Page (\d+)\]\s*$"
)

encoding = tiktoken.get_encoding(TOKENIZER_NAME)


@dataclass(frozen=True, slots=True)
class DocumentChunk:
    """A text chunk with its source document metadata."""

    document_id: UUID
    chunk_index: int
    page_number: int | None
    content: str
    token_count: int


def _split_into_pages(
    text: str,
) -> list[tuple[int | None, str]]:
    """Split PDF text using the page markers from the PDF extractor."""
    matches = list(PAGE_MARKER_PATTERN.finditer(text))

    if not matches:
        return [(None, text)]

    pages: list[tuple[int | None, str]] = []

    for index, match in enumerate(matches):
        start = match.end()
        end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(text)
        )

        page_text = text[start:end].strip()

        if page_text:
            pages.append((int(match.group(1)), page_text))

    return pages


def _chunk_page(
    text: str,
    page_number: int | None,
) -> list[tuple[str, int]]:
    """Create overlapping, paragraph-aware chunks for one page."""
    paragraphs = [
        paragraph.strip()
        for paragraph in text.split("\n\n")
        if paragraph.strip()
    ]

    chunks: list[tuple[str, int]] = []
    current_tokens: list[int] = []
    separator_tokens = encoding.encode("\n\n")

    def emit(tokens: list[int]) -> None:
        content = encoding.decode(tokens).strip()

        if content:
            chunks.append((content, len(tokens)))

    for paragraph in paragraphs:
        paragraph_tokens = encoding.encode(paragraph)

        if len(paragraph_tokens) > CHUNK_SIZE:
            if current_tokens:
                emit(current_tokens)
                current_tokens = []

            step = CHUNK_SIZE - CHUNK_OVERLAP

            for start in range(0, len(paragraph_tokens), step):
                window = paragraph_tokens[start:start + CHUNK_SIZE]
                emit(window)

                if start + CHUNK_SIZE >= len(paragraph_tokens):
                    break

            continue

        candidate = (
            current_tokens
            + (separator_tokens if current_tokens else [])
            + paragraph_tokens
        )

        if len(candidate) <= CHUNK_SIZE:
            current_tokens = candidate
            continue

        if current_tokens:
            emit(current_tokens)

        overlap_tokens = current_tokens[-CHUNK_OVERLAP:]

        available_overlap = max(
            0,
            CHUNK_SIZE - len(separator_tokens) - len(paragraph_tokens),
        )

        overlap_tokens = overlap_tokens[-available_overlap:] if available_overlap else []

        current_tokens = (
            overlap_tokens
            + (separator_tokens if overlap_tokens else [])
            + paragraph_tokens
        )

    if current_tokens:
        emit(current_tokens)

    return chunks


def chunk_document_text(
    text: str,
    document_id: UUID,
    content_type: str,
) -> list[DocumentChunk]:
    """Split extracted document text into metadata-rich token chunks."""
    if not text.strip():
        raise ValueError("Document text cannot be empty.")

    if content_type not in CONTENT_TYPE_EXTRACTORS:
        raise ValueError(
            f"Unsupported document content type: {content_type}"
        )

    pages = (
        _split_into_pages(text)
        if content_type == PDF_CONTENT_TYPE
        else [(None, text)]
    )

    document_chunks: list[DocumentChunk] = []

    for page_number, page_text in pages:
        page_chunks = _chunk_page(page_text, page_number)

        for content, token_count in page_chunks:
            document_chunks.append(
                DocumentChunk(
                    document_id=document_id,
                    chunk_index=len(document_chunks),
                    page_number=page_number,
                    content=content,
                    token_count=token_count,
                )
            )

    if not document_chunks:
        raise ValueError("No chunks could be generated from the document.")

    return document_chunks

