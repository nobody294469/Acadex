"""Offline deterministic tests for Knowledge-First Architecture & Compact AI Generation."""

import asyncio
import json
import pathlib
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models.ai_usage import AIOperation, AIProviderCall
from app.models.subject import Subject, Topic, Unit
from app.schemas.compact_ai import (
    CompactExampleAI,
    CompactExplanationAI,
    CompactNoteAI,
    CompactNoteDefinitionAI,
    CompactNoteFormulaAI,
    CompactNoteQAAI,
    CompactNoteSectionAI,
    CompactSectionAI,
    CompactVisualDefAI,
    CompactVisualExampleAI,
    CompactVisualFormulaAI,
    CompactVisualRevisionAI,
)
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.providers.groq_provider import GroqProvider
from app.services.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.services.compact_assembly import (
    assemble_structured_note,
    assemble_topic_explanation,
    assemble_visual_revision,
)
from app.services.curated_knowledge_service import (
    check_card_sufficiency,
    evaluate_curated_answer_deterministic,
    get_authoritative_grounding_facts,
    list_curated_cards,
    load_curated_library,
    match_curated_card,
    render_curated_note,
    render_curated_topic_explanation,
    render_curated_visual_revision,
)
from app.services.visual_revision_renderer import render_visual_revision_html
from app.services.visual_revision_validator import validate_visual_revision_content


def test_compact_schemas_pass_strict_json_schema():
    for cls in (CompactExplanationAI, CompactNoteAI, CompactVisualRevisionAI):
        strict = OpenAICompatibleProvider._to_strict_json_schema(cls.model_json_schema())
        assert strict is not None, f"{cls.__name__} must convert cleanly to strict json_schema"
        assert strict.get("additionalProperties") is False
        assert len(json.dumps(strict)) < 1500

    # Regression: nested 'title' properties and required lists must be preserved
    s_exp = OpenAICompatibleProvider._to_strict_json_schema(CompactExplanationAI.model_json_schema())
    ex_obj = s_exp["properties"]["examples"]["items"]
    assert "title" in ex_obj["properties"]
    assert set(ex_obj["required"]) == set(ex_obj["properties"].keys())

    s_vr = OpenAICompatibleProvider._to_strict_json_schema(CompactVisualRevisionAI.model_json_schema())
    f_obj = s_vr["properties"]["formulas"]["items"]
    w_obj = s_vr["properties"]["worked_examples"]["items"]
    assert "title" in f_obj["properties"] and "title" in f_obj["required"]
    assert "title" in w_obj["properties"] and "title" in w_obj["required"]

    # Regression: CompactNoteQAAI.marks rejects malformed punctuation strings
    with pytest.raises(Exception):
        CompactNoteQAAI(question="Q?", answer="A", marks="}, {")


def test_compact_assembly_and_renderer_compatibility():
    exp = assemble_topic_explanation(
        CompactExplanationAI(
            overview="CMOS inverter switches cleanly between VDD and GND.",
            sections=[CompactSectionAI(heading="VTC", content="Both devices saturate near $V_M$.")],
            examples=[CompactExampleAI(type="worked", title="Symmetric V_M", description="V_M = 0.9 V for V_DD = 1.8 V.")],
            key_points=["Static DC power is ideally zero.", "W_p is ~2-3x W_n."],
        ),
        title="CMOS Inverter",
        mode="detailed",
    )
    assert exp.title == "CMOS Inverter"
    assert exp.approach_used == "Direct detailed explanation"

    note = assemble_structured_note(
        CompactNoteAI(
            summary="Exam-oriented LPC2148 ADC summary.",
            sections=[CompactNoteSectionAI(heading="Channels", content="ADC0 has 6 external inputs.")],
            definitions=[CompactNoteDefinitionAI(term="ADCCLK", definition="ADC clock <= 4.5 MHz.")],
            formulas=[CompactNoteFormulaAI(name="Clock", formula="ADCCLK = PCLK / (CLKDIV + 1)", variables=["PCLK", "CLKDIV"], conditions="<= 4.5 MHz")],
            qa_pairs=[CompactNoteQAAI(question="Where is RESULT?", answer="AD0GDR[15:6]", marks="2")],
            key_takeaways=["11 ADC clocks per 10-bit conversion.", "ADC0 = VIC Ch 18."],
        ),
        title="LPC2148 ADC",
        subtitle="Embedded Systems — Unit 3",
        note_type="exam_oriented",
    )
    assert note.formulas[0].variable_definitions == ["PCLK", "CLKDIV"]
    assert note.qa_pairs[0].marks_weight == "2"

    vr = assemble_visual_revision(
        CompactVisualRevisionAI(
            learning_objective="Understand 2-input CMOS NAND topology and sizing.",
            definitions=[CompactVisualDefAI(term="PUN/PDN", definition="Parallel PMOS pull-up, series NMOS pull-down.")],
            formulas=[CompactVisualFormulaAI(title="Sizing", expression="W_n,eff = 2 W_n", conditions="2 series NMOS", example="2x width")],
            worked_examples=[CompactVisualExampleAI(title="Sizing Example", problem="Size for equal delay", steps=["Double NMOS width"], final_answer="W_n = 2x")],
            exam_tips=["Series NMOS requires 2x width."],
            verified_primitives=["cmos_nand_2"],
        ),
        title="2-Input CMOS NAND",
        subtitle="CMOS VLSI Design — Formula Sheet",
        visual_format="formula_sheet",
        detail_level="standard",
    )
    status, _report = validate_visual_revision_content(vr, expected_scope_text="CMOS VLSI Design 2-Input CMOS NAND")
    assert status in ("valid", "valid_with_warnings")
    html = render_visual_revision_html(vr)
    assert "2-Input CMOS NAND Truth Table" in html
    assert "<svg" in html


def test_openai_compatible_avoids_duplicate_schema_in_strict_mode():
    provider = GroqProvider()
    provider.api_key = "test-key-not-real"
    captured_payload = {}

    class FakeResp:
        headers = {}
        def raise_for_status(self): return None
        def json(self):
            return {
                "choices": [{"message": {"content": json.dumps({
                    "learning_objective": "Obj",
                    "definitions": [],
                    "formulas": [],
                    "worked_examples": [],
                    "exam_tips": ["Tip 1"],
                    "verified_primitives": ["cmos_nand_2"],
                })}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 200, "completion_tokens": 100, "total_tokens": 300},
            }

    async def fake_post(url, json=None, headers=None):
        captured_payload.update(json or {})
        return FakeResp()

    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(side_effect=fake_post)

    with patch("app.services.ai.providers.openai_compatible.httpx.AsyncClient", return_value=mock_client):
        obj, meta = asyncio.run(
            provider.generate_structured(
                system_prompt="System prompt.",
                user_prompt="User prompt.",
                response_schema=CompactVisualRevisionAI,
                model="qwen/qwen3.8-27b",
                max_retries=0,
            )
        )
    assert isinstance(obj, CompactVisualRevisionAI)
    assert captured_payload["response_format"]["type"] == "json_schema"
    assert captured_payload["response_format"]["json_schema"]["strict"] is True
    assert "additionalProperties" not in captured_payload["messages"][0]["content"]
    assert meta.usage.raw_usage["structured_mode"] == "json_schema_strict"


def test_curated_library_facts_matching_and_ambiguity():
    lib = load_curated_library()
    assert lib["schema_version"] == "1.1.0"
    assert len(lib["cards"]) == 10

    arm = match_curated_card("ARM7 Interrupt Handling", subject_name="Embedded Systems")
    assert arm.status == "matched" and arm.card is not None
    joined_arm = " ".join(arm.card["core_facts"] + arm.card["common_misconceptions"]) + " " + arm.card["worked_example"]
    assert "0x1008" in joined_arm and "SUBS PC, LR, #4" in joined_arm and "VICVectAddr" in joined_arm

    adc = match_curated_card("LPC2148 10-bit SAR ADC", subject_name="Embedded Systems")
    assert adc.status == "matched" and adc.card is not None
    joined_adc = " ".join(adc.card["core_facts"])
    assert "Channel 18" in joined_adc and "Channel 21" in joined_adc and "11 ADC clocks" in joined_adc

    # Conservative domain mismatch rejection
    mismatch = match_curated_card("Inverter VTC", subject_name="Operating Systems")
    assert mismatch.status == "domain_mismatch" and mismatch.card is None

    # Unknown topic rejection
    missing = match_curated_card("Nonexistent Quantum Topic", subject_name="Physics")
    assert missing.status == "not_found" and missing.card is None

    # Insufficient evidence check
    suff, msg = check_card_sufficiency(adc.card, "UART0 baud-rate divisor U0DLL U0DLM")
    assert suff is False and "does not cover" in msg


def test_domain_restrictions_preserved_on_production_registry():
    by_id = {m.model_id: m for m in ModelRegistry.list_models() if m.provider_id == "groq"}
    qwen = by_id.get("qwen/qwen3.8-27b")
    gpt120 = by_id.get("openai/gpt-oss-120b")
    assert qwen is not None and "cmos_circuits" in qwen.restricted_domains
    assert gpt120 is not None and "embedded_systems" in gpt120.restricted_domains


def _get_auth_headers(client: TestClient, email: str = "kf_student@college.edu") -> dict:
    client.post("/api/auth/register", json={"email": email, "password": "Password123!", "full_name": "KF Student"})
    res = client.post("/api/auth/login", json={"email": email, "password": "Password123!"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_direct_curated_endpoints_and_zero_quota_consumption(client: TestClient, session: Session):
    auth_headers = _get_auth_headers(client, "kf_direct@college.edu")
    # Ensure curated endpoints work with zero AI operations created
    r_list = client.get("/api/curated-knowledge/topics", headers=auth_headers)
    assert r_list.status_code == 200
    assert r_list.json()["count"] == 18
    assert r_list.json()["pack_concepts_count"] == 8
    assert r_list.json()["question_bank_count"] == 42

    r_detail = client.get(
        "/api/curated-knowledge/topics/lpc2148_adc_operation?query_focus=UART0%20U0DLL",
        headers=auth_headers,
    )
    assert r_detail.status_code == 200
    body = r_detail.json()
    assert body["provenance"] == "curated_baseline"
    assert body["sufficient_for_query"] is False
    assert "does not cover" in body["insufficiency_notice"]

    # Check imported pack concept ES.LPC2148.002 (comprehensive master md, practice bank, deterministic eval, reconciliation)
    r_pack = client.get("/api/curated-knowledge/topics/ES.LPC2148.002", headers=auth_headers)
    assert r_pack.status_code == 200
    pdata = r_pack.json()
    assert pdata["pack_id"] == "embedded_systems_v0_1_1_pilot"
    assert len(pdata["master_reference_markdown"]) > 500
    assert len(pdata["questions"]) > 0
    assert all(q["is_pyq"] is False for q in pdata["questions"])
    assert len(pdata["reconciliations"]) == 1
    assert pdata["reconciliations"][0]["unverified_claims_promoted"] is False

    q0_id = pdata["questions"][0]["question_id"]
    r_eval = client.post(
        f"/api/curated-knowledge/questions/{q0_id}/evaluate",
        json={"student_answer": "ADC0 has 6 channels, ADC1 has 8 channels, ADCCLK <= 4.5 MHz, 11 clocks, AD0GDR[15:6]."},
        headers=auth_headers,
    )
    assert r_eval.status_code == 200
    assert r_eval.json()["is_authoritative"] is False
    assert r_eval.json()["awarded_marks"] is None
    assert r_eval.json()["evaluation_mode"] == "rubric_self_check"

    # Numerical tolerance evaluation (authoritative)
    r_num = client.post(
        "/api/curated-knowledge/questions/QB-FND001-03/evaluate",
        json={"student_answer": "U = 0.45, bound = 0.78, schedulable"},
        headers=auth_headers,
    )
    assert r_num.status_code == 200
    assert r_num.json()["is_authoritative"] is True
    assert r_num.json()["evaluation_mode"] == "numeric_tolerance"
    assert r_num.json()["awarded_marks"] == 5.0

    # Unverified claims must NOT be included in authoritative AI grounding facts
    fnd_card = match_curated_card(None, concept_id="ES.FND.001").card
    assert fnd_card is not None
    assert get_authoritative_grounding_facts(fnd_card) == []

    # Uncovered topic check
    r_cov = client.get("/api/curated-knowledge/coverage?topic_title=UART0&subject_name=Embedded%20Systems", headers=auth_headers)
    assert r_cov.status_code == 200
    assert r_cov.json()["covered"] is False

    assert len(session.exec(select(AIOperation)).all()) == 0
    assert len(session.exec(select(AIProviderCall)).all()) == 0


def test_learn_and_notes_serve_curated_baseline_when_ai_unavailable(client: TestClient, session: Session):
    auth_headers = _get_auth_headers(client, "kf_offline@college.edu")
    # Create subject/unit/topic matching a curated card
    sub_res = client.post("/api/subjects", json={"name": "CMOS VLSI Design"}, headers=auth_headers)
    assert sub_res.status_code in (200, 201)
    sub_id = sub_res.json()["id"]
    unit = Unit(subject_id=sub_id, title="Combinational CMOS", order_index=1)
    session.add(unit)
    session.commit()
    session.refresh(unit)
    topic = Topic(unit_id=unit.id, title="CMOS Inverter", order_index=1)
    session.add(topic)
    session.commit()
    session.refresh(topic)

    with patch.object(settings, "AI_MODE", "unavailable"):
        learn_res = client.post(
            f"/api/topics/{topic.id}/learn/explain",
            json={"mode": "detailed", "differently": False},
            headers=auth_headers,
        )
        assert learn_res.status_code == 200
        ldata = learn_res.json()
        assert ldata["provenance"] == "curated_baseline"
        assert ldata["provider"] == "acadex_curated"

        note_res = client.post(
            "/api/notes/generate",
            json={"note_type": "exam_oriented", "unit_id": unit.id, "topic_id": topic.id},
            headers=auth_headers,
        )
        assert note_res.status_code == 200
        ndata = note_res.json()
        assert ndata["provenance"] == "curated_baseline"
        assert ndata["provider"] == "acadex_curated"

    assert len(session.exec(select(AIOperation)).all()) == 0
