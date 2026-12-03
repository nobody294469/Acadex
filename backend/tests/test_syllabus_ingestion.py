import io
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from docx import Document
from pypdf import PdfWriter
from app.models.subject import Subject, Unit, Topic


def get_token(client: TestClient, email: str = "curriculum_student@college.edu") -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": "Curriculum Student", "password": "password123"}
    )
    if res.status_code == 201:
        return res.json()["access_token"]
    login_res = client.post(
        "/api/auth/login",
        json={"email": email, "password": "password123"}
    )
    return login_res.json()["access_token"]


def create_sample_docx(text: str) -> bytes:
    doc = Document()
    for line in text.split("\n"):
        if line.strip():
            doc.add_paragraph(line.strip())
    bio = io.BytesIO()
    doc.save(bio)
    return bio.getvalue()


def create_sample_pdf(text: str) -> bytes:
    writer = PdfWriter()
    # Create blank page and attach basic text metadata/annotation or simple page
    # Since pypdf PdfWriter can write pages or blank pages:
    page = writer.add_blank_page(width=612, height=792)
    # Alternatively, create a PDF stream that contains text:
    bio = io.BytesIO()
    writer.write(bio)
    return bio.getvalue()


def test_plain_text_syllabus_extraction(client: TestClient, session: Session):
    token = get_token(client, "syllabus_text@college.edu")
    headers = {"Authorization": f"Bearer {token}"}

    sample_syllabus = """
    Course: Operating Systems
    Unit 1: Process Management
    - Process States and PCB
    - CPU Scheduling Algorithms
    - Inter-Process Communication
    
    Unit 2: Memory Management
    - Paging and Segmentation
    - Virtual Memory and Page Replacement
    - Thrashing and Working Set Model
    """

    res = client.post(
        "/api/subjects/extract-text",
        headers=headers,
        json={"text": sample_syllabus, "subject_name": "Operating Systems"}
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert "units" in data
    assert len(data["units"]) >= 2
    assert "Process Management" in data["units"][0]["title"]
    assert len(data["units"][0]["topics"]) >= 2

    # Verification: Ensure NO database records were created before confirmation
    subjects = session.exec(select(Subject)).all()
    assert len(subjects) == 0


def test_docx_file_syllabus_extraction(client: TestClient, session: Session):
    token = get_token(client, "syllabus_docx@college.edu")
    headers = {"Authorization": f"Bearer {token}"}

    docx_text = """
    Unit 1: Computer Networks
    * OSI Reference Model
    * TCP/IP Architecture
    * Packet Switching

    Unit 2: Data Link Layer
    * Framing and Error Detection
    * Sliding Window Protocol
    * Medium Access Control
    """
    docx_bytes = create_sample_docx(docx_text)

    files = {
        "file": ("syllabus.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    }
    data = {"subject_name": "Computer Networks"}

    res = client.post(
        "/api/subjects/extract-file",
        headers=headers,
        files=files,
        data=data
    )
    assert res.status_code == 200, res.text
    result = res.json()
    assert result["subject_name"] == "Computer Networks"
    assert len(result["units"]) == 2
    assert len(result["units"][0]["topics"]) >= 2


def test_unsupported_file_type_rejection(client: TestClient):
    token = get_token(client, "filetype_test@college.edu")
    headers = {"Authorization": f"Bearer {token}"}

    fake_text_bytes = b"This is plain text, not a pdf or docx"
    files = {
        "file": ("syllabus.txt", fake_text_bytes, "text/plain")
    }

    res = client.post(
        "/api/subjects/extract-file",
        headers=headers,
        files=files
    )
    assert res.status_code == 400
    assert "Unsupported file type" in res.json()["detail"]


def test_empty_or_unextractable_document_handling(client: TestClient):
    token = get_token(client, "empty_doc@college.edu")
    headers = {"Authorization": f"Bearer {token}"}

    # Empty docx with no text
    empty_docx = create_sample_docx("")
    files = {
        "file": ("empty.docx", empty_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    }

    res = client.post(
        "/api/subjects/extract-file",
        headers=headers,
        files=files
    )
    assert res.status_code == 400
    assert "contains no extractable text" in res.json()["detail"]


def test_review_edit_and_confirm_workflow(client: TestClient, session: Session):
    token = get_token(client, "workflow_user@college.edu")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Step 1 & 2: Extract from text
    raw_syllabus = """
    Unit 1: Introduction to Artificial Intelligence
    - State Space Search
    - Heuristic Search
    - Alpha Beta Pruning
    """
    extract_res = client.post(
        "/api/subjects/extract-text",
        headers=headers,
        json={"text": raw_syllabus, "subject_name": "AI Basics"}
    )
    assert extract_res.status_code == 200
    draft = extract_res.json()

    # 2. Step 3: Student modifies the draft:
    # - Renames subject
    # - Renames unit
    # - Adds a new unit and reorders topics
    edited_submission = {
        "name": "Advanced Artificial Intelligence",
        "description": "Student revised curriculum",
        "units": [
            {
                "title": "Unit 1: Search & Optimization (Renamed)",
                "order": 1,
                "topics": [
                    {"title": "State Space & Heuristic Search", "order": 1},
                    {"title": "Adversarial Search & Pruning", "order": 2}
                ]
            },
            {
                "title": "Unit 2: Knowledge Representation (Student Added)",
                "order": 2,
                "topics": [
                    {"title": "First-Order Logic", "order": 1},
                    {"title": "Ontologies & Semantic Networks", "order": 2}
                ]
            }
        ]
    }

    # 3. Step 4: Confirm
    confirm_res = client.post(
        "/api/subjects/confirm",
        headers=headers,
        json=edited_submission
    )
    assert confirm_res.status_code == 201
    confirmed_subject = confirm_res.json()
    assert confirmed_subject["name"] == "Advanced Artificial Intelligence"
    assert len(confirmed_subject["units"]) == 2
    assert confirmed_subject["units"][0]["title"] == "Unit 1: Search & Optimization (Renamed)"
    assert confirmed_subject["units"][1]["title"] == "Unit 2: Knowledge Representation (Student Added)"

    # Verify that what is in the DB matches the EDITED version, not the raw AI draft
    db_subject = session.get(Subject, confirmed_subject["id"])
    assert db_subject is not None
    assert db_subject.name == "Advanced Artificial Intelligence"
    assert len(db_subject.units) == 2


def test_extraction_requires_authentication(client: TestClient):
    res = client.post(
        "/api/subjects/extract-text",
        json={"text": "Unit 1: Some content here"}
    )
    assert res.status_code == 401


def test_embedded_system_design_line_wrapping_regression(client: TestClient):
    """Regression test ensuring wrapped lines, parenthetical expressions, and document
    section headings like 'Section1: Topics/Contents' are handled correctly.
    """
    token = get_token(client, "embedded_student@college.edu")
    headers = {"Authorization": f"Bearer {token}"}

    embedded_syllabus = """
    Course: Embedded System Design
    Section1: Topics/Contents
    Unit 1:
    Review of microcontrollers (08,
    16 bit)
    CISC and RISC comparison
    Hardware and software
    architecture
    Techno-commercial Design metrics
    Embedded Memory
    Strategic selection of
    processor/architecture and memory

    Unit 2:
    ARM Design Philosophy
    ARM evolution
    Overview of ARM7 architecture
    Programming
    model
    Execution modes and Exceptions
    PLL
    Bus architecture
    Interrupt Structure

    Section2: Topics/Contents
    Unit 3:
    LPC2148 features
    Memory map
    GPIO
    programming (LED/LCD/KEY)
    On chip peripheral programming (Timer, Interrupt, ADC, UART, SPI, I2C)
    """

    res = client.post(
        "/api/subjects/extract-text",
        headers=headers,
        json={"text": embedded_syllabus, "subject_name": "Embedded System Design"}
    )
    assert res.status_code == 200, res.text
    data = res.json()

    assert data["subject_name"] == "Embedded System Design"
    assert len(data["units"]) == 3

    # Check Unit 1 topics
    u1_topics = [t["title"] for t in data["units"][0]["topics"]]
    assert "Review of microcontrollers (08, 16 bit)" in u1_topics
    assert "CISC and RISC comparison" in u1_topics
    assert "Hardware and software architecture" in u1_topics
    assert "Techno-commercial Design metrics" in u1_topics
    assert "Embedded Memory" in u1_topics
    assert "Strategic selection of processor/architecture and memory" in u1_topics

    # Check Unit 2 topics
    u2_topics = [t["title"] for t in data["units"][1]["topics"]]
    assert "ARM Design Philosophy" in u2_topics
    assert "ARM evolution" in u2_topics
    assert "Overview of ARM7 architecture" in u2_topics
    assert "Programming model" in u2_topics
    assert "Execution modes and Exceptions" in u2_topics
    assert "PLL" in u2_topics
    assert "Bus architecture" in u2_topics
    assert "Interrupt Structure" in u2_topics

    # Check Unit 3 topics
    u3_topics = [t["title"] for t in data["units"][2]["topics"]]
    assert "LPC2148 features" in u3_topics
    assert "Memory map" in u3_topics
    assert "GPIO programming (LED/LCD/KEY)" in u3_topics
    assert "On chip peripheral programming (Timer, Interrupt, ADC, UART, SPI, I2C)" in u3_topics

    # Ensure document headers never became topics
    all_topics = u1_topics + u2_topics + u3_topics
    for topic in all_topics:
        assert "Section1" not in topic
        assert "Section2" not in topic
        assert "Topics/Contents" not in topic


def test_docx_with_wrapped_lines_and_parentheticals(client: TestClient):
    token = get_token(client, "docx_wrap@college.edu")
    headers = {"Authorization": f"Bearer {token}"}

    docx_content = """
    Section1: Topics/Contents
    Unit 1: Microprocessor Architecture
    Peripheral Interfacing and
    programming
    Serial Communication (USART,
    SPI, I2C)
    Interrupt Controller (8259A)
    """
    docx_bytes = create_sample_docx(docx_content)
    files = {
        "file": ("embedded.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    }

    res = client.post(
        "/api/subjects/extract-file",
        headers=headers,
        files=files,
        data={"subject_name": "Microprocessors"}
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert len(data["units"]) == 1
    topics = [t["title"] for t in data["units"][0]["topics"]]

    assert "Peripheral Interfacing and programming" in topics
    assert "Serial Communication (USART, SPI, I2C)" in topics
    assert "Interrupt Controller (8259A)" in topics
    for t in topics:
        assert "Section1" not in t

