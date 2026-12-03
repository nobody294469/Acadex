"""Secure document ingestion and page-aware chunking for Phase 9 PYQ papers."""

import hashlib
import io
import re
from typing import List, Tuple
from docx import Document
from fastapi import HTTPException, status
from pypdf import PdfReader

MAX_PYQ_FILE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PYQ_PAGES = 30
MAX_PYQ_TEXT_CHARS = 120000
ALLOWED_PYQ_EXTENSIONS = {".pdf", ".docx"}


def sanitize_pyq_filename(filename: str) -> str:
    base = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", base).strip("._")
    return (cleaned[:80] or "pyq_paper.pdf")


def compute_file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def normalize_question_text(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", text.lower())).strip()


def fingerprint_question_text(text: str) -> str:
    norm = normalize_question_text(text)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]


def validate_pyq_upload(filename: str, content: bytes) -> str:
    if not filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Filename is required.")
    ext = "." + filename.split(".")[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_PYQ_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Only text-based .pdf and .docx files are supported.",
        )
    if len(content) == 0 or len(content) > MAX_PYQ_FILE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File size must be between 1 byte and {MAX_PYQ_FILE_BYTES // (1024 * 1024)} MB.",
        )
    # Magic byte check
    if ext == ".pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Invalid PDF file header.")
    if ext == ".docx" and not content.startswith(b"PK\x03\x04"):
        raise HTTPException(status_code=400, detail="Invalid DOCX archive header.")
    return ext


def extract_pages_from_document(ext: str, content: bytes) -> Tuple[List[Tuple[int, str]], bool]:
    """Returns ([(page_number, text), ...], requires_transcription)."""
    pages: List[Tuple[int, str]] = []
    if ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(content))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Corrupted or unreadable PDF: {exc}")
        if len(reader.pages) > MAX_PYQ_PAGES:
            raise HTTPException(
                status_code=400,
                detail=f"PDF has {len(reader.pages)} pages; maximum supported is {MAX_PYQ_PAGES} pages.",
            )
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            pages.append((idx, txt))
        total_chars = sum(len(t) for _, t in pages)
        if total_chars < 25:
            return pages, True
        return pages, False

    if ext == ".docx":
        try:
            doc = Document(io.BytesIO(content))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Corrupted or unreadable DOCX: {exc}")
        paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_txt = " | ".join(c.text.strip() for c in row.cells if c.text.strip())
                if row_txt:
                    paras.append(row_txt)
        joined = "\n".join(paras).strip()
        if len(joined) < 25:
            return [(1, joined)], True
        return [(1, joined[:MAX_PYQ_TEXT_CHARS])], False

    raise HTTPException(status_code=400, detail=f"Unsupported extension: {ext}")


def chunk_pages_bounded(pages: List[Tuple[int, str]], max_chars_per_chunk: int = 4500) -> List[List[Tuple[int, str]]]:
    """Groups (page_num, text) into bounded chunks preserving page boundaries."""
    chunks: List[List[Tuple[int, str]]] = []
    current: List[Tuple[int, str]] = []
    cur_len = 0
    for p_num, p_txt in pages:
        if not p_txt.strip():
            continue
        if cur_len > 0 and (cur_len + len(p_txt)) > max_chars_per_chunk:
            chunks.append(current)
            current = [(p_num, p_txt)]
            cur_len = len(p_txt)
        else:
            current.append((p_num, p_txt))
            cur_len += len(p_txt)
    if current:
        chunks.append(current)
    return chunks
