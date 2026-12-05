import json
from datetime import datetime, timezone
from typing import Optional, List, Tuple
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.note import Note
from app.schemas.note import (
    NoteGenerateRequest,
    NoteUpdateRequest,
    NoteRead,
    NoteListItem,
    StructuredNoteContent,
)
from app.schemas.compact_ai import CompactNoteAI
from app.services.compact_assembly import assemble_structured_note
from app.services.llm_client import get_llm_client
from app.services.ai.types import EducationalTaskCategory
from app.prompts.generate_note import (
    GENERATE_NOTE_SYSTEM_PROMPT,
    build_generate_note_prompt,
)


class NoteService:
    @staticmethod
    def verify_ownership(
        session: Session,
        student_id: int,
        unit_id: int,
        topic_id: Optional[int] = None
    ) -> Tuple[Subject, Unit, Optional[Topic]]:
        """Validates that the Unit and optional Topic belong to a Subject owned by the authenticated student."""
        unit = session.get(Unit, unit_id)
        if not unit:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found")

        subject = session.get(Subject, unit.subject_id)
        if not subject or subject.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this subject")

        topic = None
        if topic_id is not None:
            topic = session.get(Topic, topic_id)
            if not topic:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
            if topic.unit_id != unit.id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Topic does not belong to specified unit")

        return subject, unit, topic

    @classmethod
    async def generate_or_get_note(
        cls,
        session: Session,
        student: Student,
        request: NoteGenerateRequest
    ) -> NoteRead:
        subject, unit, topic = cls.verify_ownership(session, student.id, request.unit_id, request.topic_id)

        # Check if an unedited note of this type already exists for this topic/unit
        query = select(Note).where(
            Note.student_id == student.id,
            Note.subject_id == subject.id,
            Note.unit_id == unit.id,
            Note.note_type == request.note_type
        )
        if request.topic_id is not None:
            query = query.where(Note.topic_id == request.topic_id)
        else:
            query = query.where(Note.topic_id.is_(None))

        if request.note_type == "custom" and request.custom_instruction:
            query = query.where(Note.custom_instruction == request.custom_instruction)

        existing_note = session.exec(query).first()
        req_mode = getattr(request, "grounding_mode", "syllabus_only") or "syllabus_only"
        req_mids = getattr(request, "selected_material_ids", None)

        # Return cached note only if grounding mode & selected sources also match
        if existing_note and not request.force_regenerate:
            ex_mids = json.loads(existing_note.selected_material_ids_json) if getattr(existing_note, "selected_material_ids_json", None) else []
            if (
                getattr(existing_note, "grounding_mode", "syllabus_only") == req_mode
                and (req_mids is None or sorted(req_mids) == sorted(ex_mids))
            ):
                return cls._build_note_read(existing_note, subject, unit, topic, session=session)

        from app.services.grounding_service import (
            build_grounding_prompt_block,
            normalize_grounding_mode,
            retrieve_grounding_package,
            validate_and_snapshot_citations,
        )
        topic_title = topic.title if topic else None
        from app.services.curated_knowledge_service import (
            render_curated_note,
            try_direct_curated_lookup,
        )
        curated_lookup, insuff_note = try_direct_curated_lookup(
            session=session,
            student_id=student.id,
            topic_title=topic_title or unit.title,
            subject_name=subject.name,
            grounding_mode=req_mode,
            custom_instruction=request.custom_instruction,
        )
        if curated_lookup and curated_lookup.status == "matched" and curated_lookup.card:
            curated_note = render_curated_note(
                curated_lookup.card,
                subject_name=subject.name,
                unit_title=unit.title,
                note_type=request.note_type,
                schema_version=curated_lookup.schema_version,
                insufficiency_note=insuff_note,
            )
            now = datetime.now(timezone.utc)
            model_tag = f"curated-v{curated_lookup.schema_version}:{curated_lookup.card['concept_id']}"
            cit_json = json.dumps([
                {"citation_id": f"K-{curated_lookup.card['concept_id']}", "sources": curated_lookup.card.get("sources", [])}
            ])
            warn_json = json.dumps([insuff_note] if insuff_note else [])
            if existing_note:
                existing_note.title = curated_note.title
                existing_note.content_json = curated_note.model_dump_json()
                existing_note.custom_instruction = request.custom_instruction
                existing_note.provenance = "curated_baseline"
                existing_note.provider = "acadex_curated"
                existing_note.model = model_tag
                existing_note.grounding_mode = "curated_baseline"
                existing_note.selected_material_ids_json = None
                existing_note.citations_json = cit_json
                existing_note.grounding_warnings_json = warn_json
                existing_note.is_edited = False
                existing_note.updated_at = now
                session.add(existing_note)
                session.commit()
                session.refresh(existing_note)
                return cls._build_note_read(existing_note, subject, unit, topic, session=session)
            new_note = Note(
                student_id=student.id,
                subject_id=subject.id,
                unit_id=unit.id,
                topic_id=topic.id if topic else None,
                note_type=request.note_type,
                title=curated_note.title,
                content_json=curated_note.model_dump_json(),
                custom_instruction=request.custom_instruction,
                provenance="curated_baseline",
                provider="acadex_curated",
                model=model_tag,
                grounding_mode="curated_baseline",
                selected_material_ids_json=None,
                citations_json=cit_json,
                grounding_warnings_json=warn_json,
                is_edited=False,
                created_at=now,
                updated_at=now,
            )
            session.add(new_note)
            session.commit()
            session.refresh(new_note)
            return cls._build_note_read(new_note, subject, unit, topic, session=session)
        if req_mode == "curated_only":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=curated_lookup.reason if curated_lookup else f"No curated baseline card matched '{topic_title or unit.title}'.",
            )
        eff_mode = normalize_grounding_mode(req_mode, req_mids)
        pkg = retrieve_grounding_package(
            session=session,
            subject_id=subject.id,
            student_id=student.id,
            query=f"{unit.title} {topic_title or ''}".strip(),
            grounding_mode=eff_mode,
            selected_material_ids=req_mids,
            unit_id=unit.id,
            topic_id=topic.id if topic else None,
            limit=6,
            max_context_tokens=3000,
        )
        if eff_mode == "selected_sources" and not pkg.get("sufficient_evidence", False):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=pkg.get("insufficiency_reason") or "Insufficient source evidence in selected study materials for these notes.",
            )
        grounding_block, valid_cit_map, grounding_warnings = build_grounding_prompt_block(pkg)

        llm = get_llm_client()
        prompt = build_generate_note_prompt(
            subject_name=subject.name,
            unit_title=unit.title,
            topic_title=topic_title,
            note_type=request.note_type,
            custom_instruction=request.custom_instruction
        )
        if grounding_block:
            prompt = f"{prompt}\n{grounding_block}"

        compact_note, meta = await llm.generate_structured_with_meta(
            system_prompt=GENERATE_NOTE_SYSTEM_PROMPT,
            user_prompt=prompt,
            response_schema=CompactNoteAI,
            task=EducationalTaskCategory.NOTES_GENERATION,
            student_id=student.id,
            subject_id=subject.id,
            subject_name=subject.name,
            unit_title=unit.title,
            topic_title=topic_title,
            session=session,
            max_tokens=2800,
        )
        note_title = topic_title or unit.title
        note_subtitle = f"{subject.name} — {unit.title}"
        structured_content = assemble_structured_note(
            compact_note,
            title=note_title,
            subtitle=note_subtitle,
            note_type=request.note_type,
        )

        now = datetime.now(timezone.utc)
        prov = "mock" if getattr(meta, "provider", "") == "mock" else "ai_live"
        prov_id = getattr(meta, "provider", None)
        model_id = getattr(meta, "model", None)
        text_blobs = [
            structured_content.summary,
            *[s.content for s in structured_content.sections],
            *[q.answer for q in structured_content.qa_pairs],
        ]
        cit_snaps, cit_warns = validate_and_snapshot_citations(text_blobs, valid_cit_map)
        all_warns = list(dict.fromkeys([*grounding_warnings, *cit_warns]))

        if existing_note:
            existing_note.title = structured_content.title
            existing_note.content_json = structured_content.model_dump_json()
            existing_note.custom_instruction = request.custom_instruction
            existing_note.provenance = prov
            existing_note.provider = prov_id
            existing_note.model = model_id
            existing_note.grounding_mode = eff_mode
            existing_note.selected_material_ids_json = json.dumps(req_mids) if req_mids is not None else None
            existing_note.citations_json = json.dumps(cit_snaps) if cit_snaps else None
            existing_note.grounding_warnings_json = json.dumps(all_warns) if all_warns else None
            existing_note.is_edited = False
            existing_note.updated_at = now
            session.add(existing_note)
            session.commit()
            session.refresh(existing_note)
            return cls._build_note_read(existing_note, subject, unit, topic, session=session)

        # Create new note
        new_note = Note(
            student_id=student.id,
            subject_id=subject.id,
            unit_id=unit.id,
            topic_id=topic.id if topic else None,
            note_type=request.note_type,
            title=structured_content.title,
            custom_instruction=request.custom_instruction,
            content_json=structured_content.model_dump_json(),
            provenance=prov,
            provider=prov_id,
            model=model_id,
            grounding_mode=eff_mode,
            selected_material_ids_json=json.dumps(req_mids) if req_mids is not None else None,
            citations_json=json.dumps(cit_snaps) if cit_snaps else None,
            grounding_warnings_json=json.dumps(all_warns) if all_warns else None,
            is_edited=False,
            created_at=now,
            updated_at=now
        )
        session.add(new_note)
        session.commit()
        session.refresh(new_note)

        from app.services.progress_service import ProgressService
        ProgressService.on_note_event(
            session=session,
            student_id=student.id,
            subject_id=subject.id,
            unit_id=unit.id,
            topic_id=topic.id if topic else None,
            note_id=new_note.id,
            note_title=new_note.title,
            activity_type="topic_notes_generated",
        )

        return cls._build_note_read(new_note, subject, unit, topic)

    @classmethod
    def get_note_by_id(
        cls,
        session: Session,
        note_id: int,
        student_id: int
    ) -> NoteRead:
        note = session.get(Note, note_id)
        if not note or note.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

        subject = session.get(Subject, note.subject_id)
        unit = session.get(Unit, note.unit_id)
        topic = session.get(Topic, note.topic_id) if note.topic_id else None

        from app.services.progress_service import ProgressService
        ProgressService.on_note_event(
            session=session,
            student_id=student_id,
            subject_id=note.subject_id,
            unit_id=note.unit_id,
            topic_id=note.topic_id,
            note_id=note.id,
            note_title=note.title,
            activity_type="topic_notes_opened",
        )

        return cls._build_note_read(note, subject, unit, topic)

    @classmethod
    def update_note(
        cls,
        session: Session,
        note_id: int,
        student_id: int,
        request: NoteUpdateRequest
    ) -> NoteRead:
        note = session.get(Note, note_id)
        if not note or note.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

        if request.title:
            note.title = request.title

        note.content_json = request.content.model_dump_json()
        note.is_edited = True
        note.updated_at = datetime.now(timezone.utc)

        session.add(note)
        session.commit()
        session.refresh(note)

        subject = session.get(Subject, note.subject_id)
        unit = session.get(Unit, note.unit_id)
        topic = session.get(Topic, note.topic_id) if note.topic_id else None

        return cls._build_note_read(note, subject, unit, topic)

    @classmethod
    def list_notes_for_subject(
        cls,
        session: Session,
        subject_id: int,
        student_id: int,
        unit_id: Optional[int] = None,
        topic_id: Optional[int] = None,
        note_type: Optional[str] = None
    ) -> List[NoteListItem]:
        subject = session.get(Subject, subject_id)
        if not subject or subject.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this subject")

        query = select(Note).where(
            Note.subject_id == subject_id,
            Note.student_id == student_id
        )
        if unit_id is not None:
            query = query.where(Note.unit_id == unit_id)
        if topic_id is not None:
            query = query.where(Note.topic_id == topic_id)
        if note_type is not None:
            query = query.where(Note.note_type == note_type)

        query = query.order_by(Note.updated_at.desc())
        notes = session.exec(query).all()

        results = []
        for n in notes:
            u = session.get(Unit, n.unit_id)
            t = session.get(Topic, n.topic_id) if n.topic_id else None
            results.append(
                NoteListItem(
                    id=n.id,
                    subject_id=n.subject_id,
                    unit_id=n.unit_id,
                    topic_id=n.topic_id,
                    note_type=n.note_type,
                    title=n.title,
                    custom_instruction=n.custom_instruction,
                    is_edited=n.is_edited,
                    created_at=n.created_at,
                    updated_at=n.updated_at,
                    unit_title=u.title if u else None,
                    topic_title=t.title if t else None
                )
            )
        return results

    @classmethod
    def delete_note(
        cls,
        session: Session,
        note_id: int,
        student_id: int
    ) -> None:
        note = session.get(Note, note_id)
        if not note or note.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

        session.delete(note)
        session.commit()

    @staticmethod
    def _build_note_read(
        note: Note,
        subject: Optional[Subject],
        unit: Optional[Unit],
        topic: Optional[Topic],
        session: Optional[Session] = None,
    ) -> NoteRead:
        from app.services.grounding_service import enrich_citations_with_live_status, parse_json_list
        parsed_content = StructuredNoteContent.model_validate_json(note.content_json)
        cits = (
            enrich_citations_with_live_status(session, getattr(note, "citations_json", None))
            if session is not None
            else parse_json_list(getattr(note, "citations_json", None))
        )
        return NoteRead(
            id=note.id,
            student_id=note.student_id,
            subject_id=note.subject_id,
            unit_id=note.unit_id,
            topic_id=note.topic_id,
            note_type=note.note_type,
            title=note.title,
            custom_instruction=note.custom_instruction,
            content=parsed_content,
            is_edited=note.is_edited,
            provenance=getattr(note, "provenance", "unknown"),
            provider=getattr(note, "provider", None),
            model=getattr(note, "model", None),
            grounding_mode=getattr(note, "grounding_mode", "syllabus_only"),
            selected_material_ids=parse_json_list(getattr(note, "selected_material_ids_json", None)),
            citations=cits,
            grounding_warnings=parse_json_list(getattr(note, "grounding_warnings_json", None)),
            created_at=note.created_at,
            updated_at=note.updated_at,
            unit_title=unit.title if unit else None,
            topic_title=topic.title if topic else None,
            subject_name=subject.name if subject else None
        )
