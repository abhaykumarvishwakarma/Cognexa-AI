from app.modules.ingestion.extractors.docx import extract_docx_text
from app.modules.ingestion.extractors.pdf import extract_pdf_text
from app.modules.ingestion.extractors.text import extract_txt_text

CONTENT_TYPE_EXTRACTORS = {
    "application/pdf": extract_pdf_text,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (
        extract_docx_text
    ),
    "text/plain": extract_txt_text,
}


def extract_document_text(
    file_content: bytes,
    content_type: str,
) -> str:
    """Extract text based on the document content type."""
    extractor = CONTENT_TYPE_EXTRACTORS.get(content_type)

    if extractor is None:
        raise ValueError(
            f"Unsupported document content type: {content_type}"
        )

    return extractor(file_content)
