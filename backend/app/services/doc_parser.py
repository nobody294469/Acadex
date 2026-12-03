import io
from typing import List, Tuple
from fastapi import HTTPException, status
from pypdf import PdfReader
from docx import Document

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = {".pdf", ".docx"}


def validate_file_meta(filename: str, file_bytes: bytes) -> str:
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is missing.",
        )

    ext = "." + filename.split(".")[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Only PDF (.pdf) and Word documents (.docx) are supported.",
        )

    if not file_bytes or len(file_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty.",
        )

    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File exceeds maximum allowed size of {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB.",
        )

    return ext


def extract_pages_from_pdf(content: bytes) -> List[Tuple[int, str]]:
    try:
        reader = PdfReader(io.BytesIO(content))
        pages: List[Tuple[int, str]] = []
        for idx, page in enumerate(reader.pages):
            page_text = (page.extract_text() or "").strip()
            pages.append((idx + 1, page_text))
        return pages
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unable to read PDF document: {str(e)}",
        )


def extract_text_from_pdf(content: bytes) -> str:
    pages = extract_pages_from_pdf(content)
    non_empty = [f"--- PAGE {pnum} ---\n{ptext}" for pnum, ptext in pages if ptext]
    return "\n\n".join(non_empty).strip()


def extract_text_from_docx(content: bytes) -> str:
    try:
        doc = Document(io.BytesIO(content))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    paragraphs.append(row_text)
        return "\n".join(paragraphs).strip()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unable to read Word (.docx) document: {str(e)}",
        )


def extract_text_from_document(filename: str, content: bytes) -> str:
    ext = validate_file_meta(filename, content)
    if ext == ".pdf":
        raw_text = extract_text_from_pdf(content)
    elif ext == ".docx":
        raw_text = extract_text_from_docx(content)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension: {ext}",
        )

    # Strip page marker headers before checking meaningful text length
    meaningful = "\n".join(
        ln for ln in raw_text.splitlines() if not ln.strip().startswith("--- PAGE ")
    ).strip()

    if not meaningful or len(meaningful) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "The uploaded document contains no extractable text (it may be a scanned or image-only PDF). "
                "Please copy and paste the syllabus text directly."
            ),
        )

    return raw_text
