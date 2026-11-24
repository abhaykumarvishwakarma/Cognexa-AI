def extract_txt_text(file_content: bytes) -> str:
    """Extract text from a UTF-8 encoded TXT document."""
    if not file_content:
        raise ValueError("TXT content cannot be empty.")

    try:
        extracted_text = file_content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(
            "TXT document must use UTF-8 encoding."
        ) from exc

    extracted_text = extracted_text.strip()

    if not extracted_text:
        raise ValueError("No extractable text found in the TXT document.")

    return extracted_text
