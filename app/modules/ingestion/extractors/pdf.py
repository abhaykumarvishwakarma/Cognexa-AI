from io import BytesIO

from pypdf import PdfReader


def extract_pdf_text(file_content: bytes) -> str:
    """Extract text from a PDF document."""
    if not file_content:
        raise ValueError("PDF content cannot be empty.")

    reader = PdfReader(BytesIO(file_content))

    if reader.is_encrypted:
        raise ValueError("Encrypted PDF documents are not supported.")

    extracted_pages: list[str] = []

    for page_number, page in enumerate(reader.pages, start=1):
        page_text = page.extract_text()

        if page_text and page_text.strip():
            extracted_pages.append(
                f"[Page {page_number}]\n{page_text.strip()}"
            )

    extracted_text = "\n\n".join(extracted_pages)

    if not extracted_text.strip():
        raise ValueError("No extractable text found in the PDF.")

    return extracted_text
