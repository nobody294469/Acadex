"""Local, zero-AI document extraction for Study Materials (PDF, PPTX, DOCX).

Preserves exact page, slide, and section locators, detects non-text content
(diagrams, images, equations, scanned pages), and enforces archive/size safety.
"""

from __future__ import annotations

import hashlib
import io
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from docx import Document
from pypdf import PdfReader

from app.services.doc_parser import extract_pages_from_pdf

EXTRACTION_VERSION = "13a.1"
MAX_STUDY_MATERIAL_BYTES = 25 * 1024 * 1024  # 25 MB
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 60 * 1024 * 1024  # 60 MB zip-bomb guard
MAX_ARCHIVE_ENTRIES = 2500
MAX_PASSAGE_CHARS = 1800

ALLOWED_STUDY_MATERIAL_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


@dataclass
class ExtractedPassage:
    passage_index: int
    locator_type: str  # page | slide | section
    locator_number: Optional[int]
    locator_label: str
    heading: Optional[str]
    content: str
    speaker_notes: Optional[str] = None
    has_non_text_content: bool = False
    non_text_note: Optional[str] = None


@dataclass
class ExtractionResult:
    file_ext: str
    mime_type: str
    content_hash: str
    page_or_slide_count: int
    non_text_count: int
    passages: List[ExtractedPassage] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    status: str = "ready"  # ready | ready_with_warnings


class StudyMaterialExtractionError(ValueError):
    """Raised when an uploaded study material is unsupported, malformed, encrypted, or unsafe."""


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def validate_study_material_upload(filename: str, content: bytes) -> Tuple[str, str]:
    if not filename or "\x00" in filename:
        raise StudyMaterialExtractionError("Filename is missing or invalid.")
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in ALLOWED_STUDY_MATERIAL_EXTENSIONS:
        raise StudyMaterialExtractionError(
            f"Unsupported file type '{ext}'. Supported formats: PDF (.pdf), PowerPoint (.pptx), and Word (.docx)."
        )
    if not content:
        raise StudyMaterialExtractionError("The uploaded file is empty.")
    if len(content) > MAX_STUDY_MATERIAL_BYTES:
        raise StudyMaterialExtractionError(
            f"File exceeds maximum allowed size of {MAX_STUDY_MATERIAL_BYTES // (1024 * 1024)} MB."
        )
    return ext, ALLOWED_STUDY_MATERIAL_EXTENSIONS[ext]


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4) if text else 0


def _split_long_block(text: str, max_chars: int = MAX_PASSAGE_CHARS) -> List[str]:
    cleaned = re.sub(r"\n{3,}", "\n\n", (text or "").strip())
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    chunks: List[str] = []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    if len(paragraphs) <= 1:
        paragraphs = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]

    current: List[str] = []
    cur_len = 0
    for para in paragraphs:
        if len(para) > max_chars:
            if current:
                chunks.append("\n\n".join(current))
                current, cur_len = [], 0
            for start in range(0, len(para), max_chars):
                part = para[start : start + max_chars].strip()
                if part:
                    chunks.append(part)
            continue
        added = len(para) + (2 if current else 0)
        if cur_len + added > max_chars and current:
            chunks.append("\n\n".join(current))
            current = [para]
            cur_len = len(para)
        else:
            current.append(para)
            cur_len += added
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def _validate_zip_archive(content: bytes, label: str) -> zipfile.ZipFile:
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except Exception as exc:
        raise StudyMaterialExtractionError(f"Unable to open {label} archive (corrupted or encrypted): {exc}")

    infos = zf.infolist()
    if len(infos) > MAX_ARCHIVE_ENTRIES:
        zf.close()
        raise StudyMaterialExtractionError(f"{label} archive exceeds maximum entry limit ({MAX_ARCHIVE_ENTRIES}).")

    total_uncompressed = 0
    for info in infos:
        name = info.filename
        if name.startswith("/") or name.startswith("\\") or ".." in posixpath.normpath(name).split("/"):
            zf.close()
            raise StudyMaterialExtractionError(f"Unsafe path detected inside {label} archive: {name}")
        if info.flag_bits & 0x1:
            zf.close()
            raise StudyMaterialExtractionError(f"Encrypted {label} documents are not supported.")
        total_uncompressed += max(0, info.file_size)
        if total_uncompressed > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
            zf.close()
            raise StudyMaterialExtractionError(f"{label} archive exceeds safe decompression size limit.")
    return zf


def _extract_pdf(content: bytes, ext: str, mime_type: str, content_hash: str) -> ExtractionResult:
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise StudyMaterialExtractionError("Encrypted/password-protected PDF files are not supported.")
        pages = extract_pages_from_pdf(content)
    except StudyMaterialExtractionError:
        raise
    except Exception as exc:
        raise StudyMaterialExtractionError(f"Unable to read PDF document: {exc}")

    if not pages:
        raise StudyMaterialExtractionError("The PDF contains zero readable pages.")

    # Pre-scan image signatures across pages to filter out repeated header/footer logos
    total_pages = len(pages)
    img_sig_counts: Dict[Tuple[str, int, int], int] = {}
    page_img_sigs: Dict[int, List[Tuple[str, int, int]]] = {}
    for page_num in range(1, total_pages + 1):
        sigs: List[Tuple[str, int, int]] = []
        try:
            page_obj = reader.pages[page_num - 1]
            resources = page_obj.get("/Resources") or {}
            if hasattr(resources, "get_object"):
                resources = resources.get_object()
            xobj = resources.get("/XObject") if isinstance(resources, dict) else None
            if xobj and hasattr(xobj, "get_object"):
                xobj = xobj.get_object()
            if isinstance(xobj, dict):
                for name, val in xobj.items():
                    obj = val.get_object() if hasattr(val, "get_object") else val
                    if isinstance(obj, dict) and obj.get("/Subtype") == "/Image":
                        w = int(obj.get("/Width") or 0)
                        h = int(obj.get("/Height") or 0)
                        sig = (str(name), w, h)
                        sigs.append(sig)
        except Exception:
            sigs = []
        page_img_sigs[page_num] = sigs
        for sig in set(sigs):
            img_sig_counts[sig] = img_sig_counts.get(sig, 0) + 1

    def _is_meaningful_image(sig: Tuple[str, int, int]) -> bool:
        _, w, h = sig
        if w < 60 or h < 60:
            return False
        if total_pages >= 4 and img_sig_counts.get(sig, 0) >= max(3, int(total_pages * 0.4)) and max(w, h) <= 240:
            return False
        return True

    passages: List[ExtractedPassage] = []
    warnings: List[str] = []
    low_text_pages: List[int] = []
    non_text_count = 0
    p_idx = 1

    for page_num, raw_text in pages:
        meaningful_imgs = [s for s in page_img_sigs.get(page_num, []) if _is_meaningful_image(s)]
        has_images = len(meaningful_imgs) > 0

        cleaned = (raw_text or "").strip()
        is_low_text = len(cleaned) < 40
        if is_low_text:
            low_text_pages.append(page_num)

        non_text_note = None
        if has_images and is_low_text:
            non_text_note = "Page has little extractable text and contains embedded image(s); likely scanned or diagram-only."
            non_text_count += 1
        elif has_images:
            non_text_note = "Embedded image/diagram detected on this page (text only extracted)."
            non_text_count += 1
        elif is_low_text:
            non_text_note = "Page contains little or no extractable text."
            non_text_count += 1

        if not cleaned:
            passages.append(
                ExtractedPassage(
                    passage_index=p_idx,
                    locator_type="page",
                    locator_number=page_num,
                    locator_label=f"Page {page_num}",
                    heading=None,
                    content="[No extractable text on this page — refer to original PDF page.]",
                    has_non_text_content=True,
                    non_text_note=non_text_note,
                )
            )
            p_idx += 1
            continue

        lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
        inferred_heading = lines[0][:140] if lines and len(lines[0]) <= 100 else None
        for chunk in _split_long_block(cleaned):
            passages.append(
                ExtractedPassage(
                    passage_index=p_idx,
                    locator_type="page",
                    locator_number=page_num,
                    locator_label=f"Page {page_num}",
                    heading=inferred_heading,
                    content=chunk,
                    has_non_text_content=bool(non_text_note),
                    non_text_note=non_text_note,
                )
            )
            p_idx += 1

    total_pages = len(pages)
    if len(low_text_pages) == total_pages:
        warnings.append(
            "All pages contain little or no extractable text. This PDF appears scanned or image-only; original file is preserved for viewing."
        )
    elif low_text_pages:
        preview_nums = ", ".join(str(p) for p in low_text_pages[:8])
        suffix = "..." if len(low_text_pages) > 8 else ""
        warnings.append(
            f"{len(low_text_pages)}/{total_pages} page(s) have little or no extractable text (pages {preview_nums}{suffix})."
        )
    if non_text_count and len(low_text_pages) < total_pages:
        warnings.append(
            f"Detected embedded images/diagrams on {non_text_count} page(s); visual content was not OCR'd."
        )

    return ExtractionResult(
        file_ext=ext,
        mime_type=mime_type,
        content_hash=content_hash,
        page_or_slide_count=total_pages,
        non_text_count=non_text_count,
        passages=passages,
        warnings=warnings,
        status="ready_with_warnings" if warnings else "ready",
    )


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _extract_txbody_paragraphs(elem: ET.Element) -> List[str]:
    paras: List[str] = []
    for p in elem.iter():
        if _local_name(p.tag) != "p":
            continue
        parts: List[str] = []
        for node in p.iter():
            ln = _local_name(node.tag)
            if ln in ("t", "delText") and node.text:
                parts.append(node.text)
            elif ln == "br":
                parts.append("\n")
        line = "".join(parts).strip()
        if line:
            paras.append(line)
    return paras


def _extract_pptx(content: bytes, ext: str, mime_type: str, content_hash: str) -> ExtractionResult:
    zf = _validate_zip_archive(content, "PPTX")
    try:
        names = set(zf.namelist())
        if "ppt/presentation.xml" not in names:
            raise StudyMaterialExtractionError("Invalid PPTX file: missing ppt/presentation.xml.")

        # Resolve ordered slide paths via presentation.xml + presentation.xml.rels
        pres_root = ET.fromstring(zf.read("ppt/presentation.xml"))
        rels_map: Dict[str, str] = {}
        if "ppt/_rels/presentation.xml.rels" in names:
            rels_root = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
            for rel in rels_root:
                rid = rel.attrib.get("Id")
                target = rel.attrib.get("Target", "")
                if rid and target:
                    norm = posixpath.normpath(posixpath.join("ppt", target.lstrip("/")))
                    rels_map[rid] = norm

        slide_paths: List[str] = []
        for sld_id in pres_root.iter():
            if _local_name(sld_id.tag) == "sldId":
                rid = next((v for k, v in sld_id.attrib.items() if k.endswith("}id") or k == "r:id"), None)
                if rid and rid in rels_map and rels_map[rid] in names:
                    slide_paths.append(rels_map[rid])

        if not slide_paths:
            slide_paths = sorted(
                [n for n in names if re.match(r"^ppt/slides/slide\d+\.xml$", n)],
                key=lambda p: int(re.search(r"(\d+)", posixpath.basename(p)).group(1)),
            )

        if not slide_paths:
            raise StudyMaterialExtractionError("The PPTX presentation contains no readable slides.")

        passages: List[ExtractedPassage] = []
        warnings: List[str] = []
        empty_slides: List[int] = []
        non_text_count = 0
        p_idx = 1

        for slide_idx, slide_path in enumerate(slide_paths, start=1):
            slide_root = ET.fromstring(zf.read(slide_path))
            title_parts: List[str] = []
            body_parts: List[str] = []

            # Walk shapes (including grouped shapes via iter) & tables
            for sp in slide_root.iter():
                tag_name = _local_name(sp.tag)
                if tag_name == "sp":
                    ph_type = ""
                    for ph in sp.iter():
                        if _local_name(ph.tag) == "ph":
                            ph_type = ph.attrib.get("type", "")
                            break
                    tx_paras: List[str] = []
                    for child in sp:
                        if _local_name(child.tag) == "txBody":
                            tx_paras.extend(_extract_txbody_paragraphs(child))
                    if not tx_paras:
                        continue
                    if ph_type in ("title", "ctrTitle", "subTitle"):
                        title_parts.extend(tx_paras)
                    else:
                        body_parts.extend(tx_paras)
                elif tag_name == "tbl":
                    table_rows: List[str] = []
                    for tr in sp:
                        if _local_name(tr.tag) != "tr":
                            continue
                        cells: List[str] = []
                        for tc in tr:
                            if _local_name(tc.tag) != "tc":
                                continue
                            cell_text = " ".join(_extract_txbody_paragraphs(tc)).strip()
                            cells.append(cell_text)
                        if any(cells):
                            table_rows.append(" | ".join(cells))
                    if table_rows:
                        body_parts.append("\n".join(table_rows))

            # Detect images, diagrams, charts, and OMML equations
            pic_count = sum(1 for n in slide_root.iter() if _local_name(n.tag) == "pic")
            chart_count = sum(1 for n in slide_root.iter() if _local_name(n.tag) in ("chart", "relIds"))
            math_count = sum(1 for n in slide_root.iter() if _local_name(n.tag) in ("oMath", "oMathPara"))

            # Speaker notes via slide _rels
            speaker_notes: Optional[str] = None
            slide_dir = posixpath.dirname(slide_path)
            slide_rels_path = posixpath.join(slide_dir, "_rels", posixpath.basename(slide_path) + ".rels")
            if slide_rels_path in names:
                s_rels_root = ET.fromstring(zf.read(slide_rels_path))
                for rel in s_rels_root:
                    if "notesSlide" in rel.attrib.get("Type", ""):
                        target = rel.attrib.get("Target", "")
                        notes_path = posixpath.normpath(posixpath.join(slide_dir, target))
                        if notes_path in names:
                            notes_root = ET.fromstring(zf.read(notes_path))
                            note_lines: List[str] = []
                            for sp in notes_root.iter():
                                if _local_name(sp.tag) == "sp":
                                    is_sld_num = any(
                                        _local_name(ph.tag) == "ph" and ph.attrib.get("type") == "sldNum"
                                        for ph in sp.iter()
                                    )
                                    if is_sld_num:
                                        continue
                                    for child in sp:
                                        if _local_name(child.tag) == "txBody":
                                            note_lines.extend(_extract_txbody_paragraphs(child))
                            joined_notes = "\n".join(note_lines).strip()
                            if joined_notes:
                                speaker_notes = joined_notes
                        break

            slide_title = " — ".join(dict.fromkeys(title_parts)).strip()[:160] if title_parts else None
            locator_label = f"Slide {slide_idx}: {slide_title}" if slide_title else f"Slide {slide_idx}"
            slide_text = "\n".join(dict.fromkeys(body_parts)).strip()
            if slide_title and not slide_text:
                slide_text = slide_title
            elif slide_title and slide_title not in slide_text:
                slide_text = f"{slide_title}\n\n{slide_text}"

            non_text_bits: List[str] = []
            if pic_count:
                non_text_bits.append(f"{pic_count} image/diagram(s)")
            if chart_count:
                non_text_bits.append(f"{chart_count} chart/SmartArt object(s)")
            if math_count:
                non_text_bits.append(f"{math_count} Office math equation(s)")
            non_text_note = (
                f"Detected {', '.join(non_text_bits)} on slide (visual content not OCR'd)."
                if non_text_bits
                else None
            )
            if non_text_note:
                non_text_count += 1

            if not slide_text and not speaker_notes:
                empty_slides.append(slide_idx)
                slide_text = "[No extractable text on this slide — refer to original PPTX slide.]"

            chunks = _split_long_block(slide_text) or [slide_text]
            for c_idx, chunk in enumerate(chunks):
                passages.append(
                    ExtractedPassage(
                        passage_index=p_idx,
                        locator_type="slide",
                        locator_number=slide_idx,
                        locator_label=locator_label,
                        heading=slide_title,
                        content=chunk,
                        speaker_notes=speaker_notes if c_idx == 0 else None,
                        has_non_text_content=bool(non_text_note),
                        non_text_note=non_text_note,
                    )
                )
                p_idx += 1

        if empty_slides:
            warnings.append(
                f"{len(empty_slides)}/{len(slide_paths)} slide(s) contain no extractable text (slides {', '.join(str(s) for s in empty_slides[:8])})."
            )
        if non_text_count:
            warnings.append(
                f"Detected non-text diagrams, images, charts, or equations on {non_text_count} slide(s); original PPTX is preserved."
            )

        return ExtractionResult(
            file_ext=ext,
            mime_type=mime_type,
            content_hash=content_hash,
            page_or_slide_count=len(slide_paths),
            non_text_count=non_text_count,
            passages=passages,
            warnings=warnings,
            status="ready_with_warnings" if warnings else "ready",
        )
    except StudyMaterialExtractionError:
        raise
    except Exception as exc:
        raise StudyMaterialExtractionError(f"Unable to parse PPTX presentation: {exc}")
    finally:
        zf.close()


def _extract_docx(content: bytes, ext: str, mime_type: str, content_hash: str) -> ExtractionResult:
    zf = _validate_zip_archive(content, "DOCX")
    zf.close()

    try:
        doc = Document(io.BytesIO(content))
    except Exception as exc:
        raise StudyMaterialExtractionError(f"Unable to read Word (.docx) document: {exc}")

    sections: List[Tuple[Optional[str], List[str], bool]] = []
    cur_heading: Optional[str] = None
    cur_blocks: List[str] = []
    cur_has_nontext = False
    non_text_count = 0

    para_map = {p._element: p for p in doc.paragraphs}
    table_map = {t._element: t for t in doc.tables}

    for child in doc.element.body:
        tag = _local_name(child.tag)
        if tag == "p" and child in para_map:
            p = para_map[child]
            text = (p.text or "").strip()
            has_nontext = any(_local_name(n.tag) in ("drawing", "pict", "oMath", "oMathPara") for n in child.iter())
            if has_nontext:
                cur_has_nontext = True
                non_text_count += 1
            style_name = (p.style.name if p.style else "") or ""
            is_heading = style_name.lower().startswith("heading") or style_name.lower() in ("title", "subtitle")
            if is_heading and text:
                if cur_blocks or cur_has_nontext:
                    sections.append((cur_heading, cur_blocks, cur_has_nontext))
                cur_heading = text[:160]
                cur_blocks = [text]
                cur_has_nontext = has_nontext
            elif text:
                cur_blocks.append(text)
        elif tag == "tbl" and child in table_map:
            tbl = table_map[child]
            rows_txt: List[str] = []
            for row in tbl.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    rows_txt.append(" | ".join(cells))
            if rows_txt:
                cur_blocks.append("\n".join(rows_txt))

    if cur_blocks or cur_has_nontext:
        sections.append((cur_heading, cur_blocks, cur_has_nontext))

    if not sections:
        raise StudyMaterialExtractionError("The Word (.docx) document contains no extractable text.")

    passages: List[ExtractedPassage] = []
    p_idx = 1
    for sec_idx, (heading, blocks, has_nt) in enumerate(sections, start=1):
        sec_text = "\n\n".join(blocks).strip()
        if not sec_text:
            continue
        locator_label = f"Section {sec_idx}: {heading}" if heading else f"Section {sec_idx}"
        nt_note = "Embedded image/equation detected in this section (not OCR'd)." if has_nt else None
        for chunk in _split_long_block(sec_text):
            passages.append(
                ExtractedPassage(
                    passage_index=p_idx,
                    locator_type="section",
                    locator_number=sec_idx,
                    locator_label=locator_label,
                    heading=heading,
                    content=chunk,
                    has_non_text_content=has_nt,
                    non_text_note=nt_note,
                )
            )
            p_idx += 1

    warnings: List[str] = [
        "DOCX files do not store fixed physical page numbers; section-level locators are preserved instead."
    ]
    if non_text_count:
        warnings.append(
            f"Detected {non_text_count} embedded image(s) or equation(s); visual content was not OCR'd."
        )

    return ExtractionResult(
        file_ext=ext,
        mime_type=mime_type,
        content_hash=content_hash,
        page_or_slide_count=0,
        non_text_count=non_text_count,
        passages=passages,
        warnings=warnings,
        status="ready_with_warnings",
    )


def extract_study_material(filename: str, content: bytes) -> ExtractionResult:
    """Validates and extracts structured passages with locators from PDF, PPTX, or DOCX."""
    ext, mime_type = validate_study_material_upload(filename, content)
    content_hash = compute_sha256(content)
    if ext == ".pdf":
        return _extract_pdf(content, ext, mime_type, content_hash)
    if ext == ".pptx":
        return _extract_pptx(content, ext, mime_type, content_hash)
    if ext == ".docx":
        return _extract_docx(content, ext, mime_type, content_hash)
    raise StudyMaterialExtractionError(f"Unsupported file extension: {ext}")


def render_pdf_page_png(content: bytes, page_number: int, scale: float = 1.5) -> Optional[Dict[str, Any]]:
    """Bounded local rendering of a single PDF page (for vector diagrams) via pypdfium2."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return None
    try:
        pdf = pdfium.PdfDocument(content)
        if page_number < 1 or page_number > len(pdf):
            pdf.close()
            return None
        page = pdf[page_number - 1]
        bitmap = page.render(scale=scale)
        pil_image = bitmap.to_pil()
        buf = io.BytesIO()
        pil_image.save(buf, format="PNG", optimize=True)
        png_bytes = buf.getvalue()
        page.close()
        pdf.close()
        if not png_bytes or len(png_bytes) > 1_500_000:
            return None
        return {
            "index": 0,
            "name": f"page_{page_number}_render.png",
            "mime_type": "image/png",
            "data": png_bytes,
            "source_kind": "rendered_page",
        }
    except Exception:
        return None


def extract_pdf_page_images(
    content: bytes,
    page_number: int,
    allow_page_render: bool = True,
) -> List[Dict[str, Any]]:
    """Extracts non-logo embedded images from a specific 1-based PDF page locally.
    Falls back to bounded single-page PNG rendering when a page has no extractable
    raster images (e.g. vector-graphics diagrams) and allow_page_render is True.
    """
    reader = PdfReader(io.BytesIO(content))
    if page_number < 1 or page_number > len(reader.pages):
        return []
    total_pages = len(reader.pages)
    # Count image filenames across pages to skip repeated header/footer logos
    name_counts: Dict[str, int] = {}
    if total_pages >= 4:
        for pg in reader.pages:
            try:
                seen_names = {img.name for img in pg.images}
                for nm in seen_names:
                    name_counts[nm] = name_counts.get(nm, 0) + 1
            except Exception:
                continue

    page = reader.pages[page_number - 1]
    out: List[Dict[str, Any]] = []
    try:
        page_images = list(page.images)
    except Exception:
        page_images = []
    for idx, img in enumerate(page_images):
        data = getattr(img, "data", b"") or b""
        if len(data) < 400:
            continue
        if total_pages >= 4 and name_counts.get(img.name, 0) >= max(3, int(total_pages * 0.4)) and len(data) < 12000:
            continue
        ext = (Path(img.name).suffix or ".png").lower()
        if ext in (".jpg", ".jpeg"):
            mime = "image/jpeg"
        elif ext == ".png":
            mime = "image/png"
        elif ext == ".webp":
            mime = "image/webp"
        else:
            # Convert JP2/TIFF/BMP etc. to PNG via Pillow so multimodal providers accept it
            try:
                from PIL import Image
                with Image.open(io.BytesIO(data)) as pil_im:
                    buf = io.BytesIO()
                    pil_im.convert("RGB").save(buf, format="PNG", optimize=True)
                    data = buf.getvalue()
                mime = "image/png"
            except Exception:
                continue
        out.append({"index": idx, "name": img.name, "mime_type": mime, "data": data, "source_kind": "embedded_image"})

    if not out and allow_page_render:
        rendered = render_pdf_page_png(content, page_number)
        if rendered:
            out.append(rendered)
    return out
