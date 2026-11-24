from io import BytesIO

from docx import Document


def extract_docx_text(file_content: bytes) -> str:
    """Extract paragraphs and table content from a DOCX document."""
    if not file_content:
        raise ValueError("DOCX content cannot be empty.")

    document = Document(BytesIO(file_content))

    extracted_parts: list[str] = []

    for paragraph in document.paragraphs:
        text = paragraph.text.strip()

        if text:
            extracted_parts.append(text)

    for table in document.tables:
        for row in table.rows:
            cells = [
                cell.text.strip()
                for cell in row.cells
                if cell.text.strip()
            ]

            if cells:
                extracted_parts.append(" | ".join(cells))

    extracted_text = "\n\n".join(extracted_parts)

    if not extracted_text.strip():
        raise ValueError("No extractable text found in the DOCX.")

    return extracted_text
