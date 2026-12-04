"""Phase 13A regression tests: local Study Materials ingestion (PDF, PPTX, DOCX),
FTS5/BM25 retrieval, course isolation, duplicate/error handling, re-indexing,
and safe course deletion. Zero live AI calls.
"""

from __future__ import annotations

import io
import uuid
import zipfile

import pytest
from docx import Document
from fastapi import HTTPException
from pypdf import PdfWriter
from sqlmodel import Session, SQLModel, create_engine, select

from app.models.student import Student
from app.models.study_material import StudyMaterial, StudyMaterialPassage
from app.models.subject import Subject, Topic, Unit
from app.services.storage import LocalStorageBackend
from app.services.study_material_extractor import (
    StudyMaterialExtractionError,
    extract_study_material,
)
from app.services.study_material_service import StudyMaterialService
from app.services.subject_service import delete_subject


def _make_engine():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def _build_minimal_pdf(pages_text: list[str]) -> bytes:
    """Builds a valid multi-page PDF with real Helvetica text streams (no external deps)."""
    objects: list[bytes] = []
    # 1: Catalog, 2: Pages, 3: Font
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{4 + i * 2} 0 R" for i in range(len(pages_text)))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages_text)} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    for i, text in enumerate(pages_text):
        page_obj_id = 4 + i * 2
        stream_obj_id = page_obj_id + 1
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream_data = f"BT /F1 12 Tf 50 750 Td ({safe}) Tj ET".encode("latin-1", errors="ignore")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {stream_obj_id} 0 R >>".encode()
        )
        objects.append(f"<< /Length {len(stream_data)} >>\nstream\n".encode() + stream_data + b"\nendstream")

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(buf.tell())
        buf.write(f"{idx} 0 obj\n".encode())
        buf.write(obj)
        buf.write(b"\nendobj\n")
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode())
    buf.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
    return buf.getvalue()


def _build_blank_pdf(num_pages: int = 2) -> bytes:
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=612, height=792)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _build_pptx(slides: list[dict]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        sld_ids = []
        rels = []
        for idx, s in enumerate(slides, start=1):
            rid = f"rId{idx}"
            sld_ids.append(f'<p:sldId id="{255 + idx}" r:id="{rid}"/>')
            rels.append(
                f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{idx}.xml"/>'
            )

            table_xml = ""
            if s.get("table"):
                rows_xml = ""
                for row in s["table"]:
                    cells_xml = "".join(
                        f'<a:tc><a:txBody><a:bodyPr/><a:p><a:r><a:t>{cell}</a:t></a:r></a:p></a:txBody></a:tc>'
                        for cell in row
                    )
                    rows_xml += f"<a:tr>{cells_xml}</a:tr>"
                table_xml = f"<p:graphicFrame><a:graphic><a:graphicData><a:tbl>{rows_xml}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>"

            pic_xml = "<p:pic><p:nvPicPr/></p:pic>" if s.get("has_image") else ""
            math_xml = "<m:oMath xmlns:m='http://schemas.openxmlformats.org/officeDocument/2006/math'><m:t>O(n log n)</m:t></m:oMath>" if s.get("has_math") else ""

            slide_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                "<p:cSld><p:spTree>"
                '<p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
                f'<p:txBody><a:p><a:r><a:t>{s.get("title", "")}</a:t></a:r></a:p></p:txBody></p:sp>'
                '<p:sp><p:nvSpPr><p:nvPr/></p:nvSpPr>'
                f'<p:txBody><a:p><a:r><a:t>{s.get("body", "")}</a:t></a:r></a:p></p:txBody></p:sp>'
                f"{table_xml}{pic_xml}{math_xml}"
                "</p:spTree></p:cSld></p:sld>"
            )
            zf.writestr(f"ppt/slides/slide{idx}.xml", slide_xml)

            if s.get("notes"):
                zf.writestr(
                    f"ppt/slides/_rels/slide{idx}.xml.rels",
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" Target="../notesSlides/notesSlide{idx}.xml"/>'
                    "</Relationships>",
                )
                zf.writestr(
                    f"ppt/notesSlides/notesSlide{idx}.xml",
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                    "<p:cSld><p:spTree><p:sp><p:nvSpPr><p:nvPr/></p:nvSpPr>"
                    f'<p:txBody><a:p><a:r><a:t>{s["notes"]}</a:t></a:r></a:p></p:txBody>'
                    "</p:sp></p:spTree></p:cSld></p:notes>",
                )

        zf.writestr(
            "ppt/presentation.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f"<p:sldIdLst>{''.join(sld_ids)}</p:sldIdLst></p:presentation>",
        )
        zf.writestr(
            "ppt/_rels/presentation.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{''.join(rels)}</Relationships>",
        )
    return buf.getvalue()


def _build_docx() -> bytes:
    doc = Document()
    doc.add_heading("Unit 3: Greedy Algorithms", level=1)
    doc.add_paragraph("Fractional Knapsack allows taking fractions of items sorted by value-to-weight ratio.")
    tbl = doc.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Algorithm"
    tbl.cell(0, 1).text = "Complexity"
    tbl.cell(1, 0).text = "Huffman Coding"
    tbl.cell(1, 1).text = "O(n log n)"
    doc.add_heading("Prim's Minimum Spanning Tree", level=2)
    doc.add_paragraph("Prim's algorithm grows the MST greedily from a starting vertex using a min-heap.")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def test_pdf_pptx_docx_extraction_and_error_guards():
    # 1. PDF with page locators
    pdf_bytes = _build_minimal_pdf([
        "Unit 3 Greedy Strategy and Fractional Knapsack",
        "Huffman Coding builds an optimal prefix tree in O(n log n).",
    ])
    pdf_res = extract_study_material("daa_unit3.pdf", pdf_bytes)
    assert pdf_res.page_or_slide_count == 2
    assert pdf_res.passages[0].locator_label == "Page 1"
    assert pdf_res.passages[1].locator_label == "Page 2"
    assert "Huffman Coding" in pdf_res.passages[1].content

    # 2. Image-only / blank PDF reports warning honestly (never silently ready)
    blank_res = extract_study_material("scanned.pdf", _build_blank_pdf(2))
    assert blank_res.status == "ready_with_warnings"
    assert blank_res.non_text_count == 2
    assert any("scanned or image-only" in w.lower() for w in blank_res.warnings)

    # 3. PPTX preserves slide order, tables, speaker notes separately, and non-text detection
    pptx_bytes = _build_pptx([
        {
            "title": "Fractional Knapsack",
            "body": "Sort items by profit per unit weight.",
            "table": [["Item", "Ratio"], ["A", "6.0"]],
            "notes": "Remind students this differs from 0/1 Knapsack DP.",
            "has_image": True,
        },
        {
            "title": "Huffman Coding",
            "body": "Merge two lowest-frequency nodes repeatedly.",
            "has_math": True,
        },
    ])
    pptx_res = extract_study_material("greedy_slides.pptx", pptx_bytes)
    assert pptx_res.page_or_slide_count == 2
    assert pptx_res.passages[0].locator_label == "Slide 1: Fractional Knapsack"
    assert "Item | Ratio" in pptx_res.passages[0].content
    assert pptx_res.passages[0].speaker_notes == "Remind students this differs from 0/1 Knapsack DP."
    assert pptx_res.passages[0].has_non_text_content is True
    assert pptx_res.passages[1].locator_label == "Slide 2: Huffman Coding"
    assert pptx_res.passages[1].has_non_text_content is True

    # 4. DOCX preserves sections and tables without inventing page numbers
    docx_res = extract_study_material("greedy_notes.docx", _build_docx())
    assert docx_res.page_or_slide_count == 0
    assert all(p.locator_type == "section" for p in docx_res.passages)
    assert any("Huffman Coding | O(n log n)" in p.content for p in docx_res.passages)

    # 5. Unsupported, empty, corrupted, and path-traversal archives fail cleanly
    with pytest.raises(StudyMaterialExtractionError):
        extract_study_material("notes.exe", b"MZ...")
    with pytest.raises(StudyMaterialExtractionError):
        extract_study_material("empty.pdf", b"")
    with pytest.raises(StudyMaterialExtractionError):
        extract_study_material("corrupt.pptx", b"not-a-zip")

    bad_zip = io.BytesIO()
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../../evil.xml", "<bad/>")
    with pytest.raises(StudyMaterialExtractionError, match="Unsafe path"):
        extract_study_material("evil.pptx", bad_zip.getvalue())


def test_study_material_lifecycle_retrieval_isolation_and_course_delete(tmp_path, monkeypatch):
    storage = LocalStorageBackend(base_dir=str(tmp_path))
    monkeypatch.setattr("app.services.study_material_service.get_storage", lambda: storage)

    engine = _make_engine()
    with Session(engine) as session:
        s1 = Student(email=f"s1_{uuid.uuid4().hex[:6]}@example.com", full_name="S1", hashed_password="h")
        s2 = Student(email=f"s2_{uuid.uuid4().hex[:6]}@example.com", full_name="S2", hashed_password="h")
        session.add_all([s1, s2])
        session.flush()

        subj1 = Subject(student_id=s1.id, name="DAA")
        subj2 = Subject(student_id=s1.id, name="ESD")
        subj_other = Subject(student_id=s2.id, name="Other DAA")
        session.add_all([subj1, subj2, subj_other])
        session.flush()

        u3 = Unit(subject_id=subj1.id, title="Unit III: Greedy Technique", order=3)
        u4 = Unit(subject_id=subj1.id, title="Unit IV: Dynamic Programming", order=4)
        session.add_all([u3, u4])
        session.flush()
        t_fk = Topic(unit_id=u3.id, title="Fractional Knapsack", order=1)
        session.add(t_fk)
        session.commit()

        pptx_bytes = _build_pptx([
            {"title": "Fractional Knapsack", "body": "Greedy choice takes highest value/weight ratio."},
            {"title": "Prim's Algorithm", "body": "Minimum spanning tree using priority queue."},
        ])
        docx_bytes = _build_docx()

        mat1 = StudyMaterialService.upload_and_ingest(
            session, subj1.id, s1.id, "greedy_slides.pptx", pptx_bytes, unit_id=u3.id, topic_id=t_fk.id
        )
        mat2 = StudyMaterialService.upload_and_ingest(
            session, subj1.id, s1.id, "greedy_notes.docx", docx_bytes, unit_id=None
        )
        # Duplicate hash in same course rejected
        with pytest.raises(HTTPException) as dup_exc:
            StudyMaterialService.upload_and_ingest(session, subj1.id, s1.id, "copy.pptx", pptx_bytes)
        assert dup_exc.value.status_code == 409

        # Same file in DIFFERENT course is allowed & isolated
        mat_other = StudyMaterialService.upload_and_ingest(session, subj_other.id, s2.id, "greedy.pptx", pptx_bytes)

        # FTS5 retrieval with course isolation + unassigned source inclusion + unit boost
        ret = StudyMaterialService.retrieve_passages(
            session, subj1.id, s1.id, "Fractional Knapsack ratio", unit_id=u3.id
        )
        assert ret["retrieval_engine"] == "sqlite_fts5_bm25"
        assert ret["sufficient_evidence"] is True
        assert all(r["material_id"] in {mat1.id, mat2.id} for r in ret["results"])
        assert ret["results"][0]["locator_label"] == "Slide 1: Fractional Knapsack"

        # Explicit source selection filters strictly to selected material_ids
        sel_ret = StudyMaterialService.retrieve_passages(
            session, subj1.id, s1.id, "Huffman Coding", material_ids=[mat2.id]
        )
        assert len(sel_ret["results"]) >= 1
        assert all(r["material_id"] == mat2.id for r in sel_ret["results"])

        # Cross-student isolation
        with pytest.raises(HTTPException) as iso_exc:
            StudyMaterialService.get_material(session, mat1.id, s2.id)
        assert iso_exc.value.status_code == 404

        # Phase 13B reusable context contract
        ctx_pkg = StudyMaterialService.build_generation_context(
            session, subj1.id, s1.id, "Fractional Knapsack", grounding_mode="syllabus_plus_selected_sources"
        )
        assert ctx_pkg["sufficient_evidence"] is True
        assert ctx_pkg["total_estimated_tokens"] > 0
        assert "untrusted academic reference data" in ctx_pkg["untrusted_source_notice"].lower()

        # Re-indexing & deletion clean up FTS5 index
        StudyMaterialService.reindex_material(session, mat1.id, s1.id)
        StudyMaterialService.delete_material(session, mat1.id, s1.id)
        after_del = StudyMaterialService.retrieve_passages(session, subj1.id, s1.id, "Prim's Algorithm")
        assert all(r["material_id"] != mat1.id for r in after_del["results"])

        # Safe course deletion cleans up remaining materials, passages, FTS5 rows, and files
        assert delete_subject(session, subj1.id, s1.id) is True
        assert session.exec(select(StudyMaterial).where(StudyMaterial.subject_id == subj1.id)).all() == []
        assert session.exec(select(StudyMaterialPassage).where(StudyMaterialPassage.subject_id == subj1.id)).all() == []
        # Other student's material remains intact
        assert StudyMaterialService.get_material(session, mat_other.id, s2.id).id == mat_other.id
