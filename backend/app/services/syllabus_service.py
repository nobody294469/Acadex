from typing import Optional
from app.core.config import settings
from app.prompts.syllabus_extraction import (
    SYSTEM_PROMPT,
    format_syllabus_prompt,
    RESPONSE_SCHEMA,
)
from app.schemas.syllabus import (
    DetectedSubjectSection,
    SupplementarySection,
    SyllabusExtractionResult,
    TopicExtraction,
)
from app.services.llm_client import get_llm_client
from app.services.syllabus_preprocessor import (
    normalize_topic_title,
    segment_syllabus_document,
    split_comma_separated_topics,
)
from app.services.ai.types import EducationalTaskCategory


async def extract_syllabus_from_text(
    raw_text: str,
    subject_name: Optional[str] = None,
    page_range: Optional[str] = None,
) -> SyllabusExtractionResult:
    """Section-aware syllabus extraction pipeline.
    1. Deterministically segments document into metadata, theory lines, supplementary sections, and multi-subject candidates.
    2. Invokes AI/mock extraction strictly on bounded theory content.
    3. Preserves supplementary sections separately so labs/COs/references never contaminate theory units.
    """
    seg = segment_syllabus_document(
        raw_text=raw_text,
        subject_hint=subject_name,
        page_range=page_range,
    )

    theory_text = "\n".join(ln for _p, ln in seg.theory_lines).strip()
    if not theory_text:
        theory_text = raw_text.strip()

    client = get_llm_client()
    user_prompt = format_syllabus_prompt(
        raw_text=theory_text,
        subject_name=seg.subject_name or subject_name,
        course_code=seg.course_code,
    )

    result = await client.generate_structured(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_schema=RESPONSE_SCHEMA,
        task=EducationalTaskCategory.SYLLABUS_EXTRACTION,
        subject_name=seg.subject_name or subject_name,
    )

    # Merge deterministic metadata & supplementary separation
    if not result.subject_name and seg.subject_name:
        result.subject_name = seg.subject_name
    if not result.course_code and seg.course_code:
        result.course_code = seg.course_code
    if not result.teaching_hours and seg.teaching_hours:
        result.teaching_hours = seg.teaching_hours

    if seg.supplementary_sections and not result.supplementary_sections:
        result.supplementary_sections = [
            SupplementarySection.model_validate(s) for s in seg.supplementary_sections
        ]
    if seg.detected_subjects and not result.detected_subjects:
        result.detected_subjects = [
            DetectedSubjectSection.model_validate(d) for d in seg.detected_subjects
        ]

    for w in seg.warnings:
        if w not in result.warnings:
            result.warnings.append(w)

    result.is_mock = settings.AI_MODE.lower() == "mock"
    normalize_extraction_subtopics(result)
    return result


_CONTAINER_PREFIXES = (
    "general strategy",
    "backtracking general strategy",
    "branch and bound general strategy",
    "exhaustive search",
    "minimum spanning tree",
)


def normalize_extraction_subtopics(result: SyllabusExtractionResult) -> SyllabusExtractionResult:
    """Deterministically promotes multi-item or strategy-container subtopics into unit-scoped
    topics so individual algorithms (e.g. 0/1 Knapsack, Floyd's, Prim's, Master's theorem)
    can be selected independently in Learn, Notes, Tests, and TopicProgress without merging
    across units.
    """
    for u_idx, unit in enumerate(result.units):
        unit.order = u_idx + 1
        unit.title = unit.title.strip()
        normalized: list[TopicExtraction] = []
        for topic in unit.topics:
            topic.title = normalize_topic_title(topic.title)
            subs = [normalize_topic_title(s) for s in (topic.subtopics or []) if s and s.strip()]
            is_container = any(p in topic.title.lower() for p in _CONTAINER_PREFIXES)
            if not subs and len(topic.title) > 75 and ("," in topic.title or ";" in topic.title):
                split_items = split_comma_separated_topics(topic.title)
                if len(split_items) > 1:
                    for item in split_items:
                        normalized.append(
                            TopicExtraction(
                                title=item,
                                order=len(normalized) + 1,
                                description=topic.description,
                                subtopics=[],
                                source_page=topic.source_page,
                                source_excerpt=topic.source_excerpt or topic.title[:240],
                                uncertain=topic.uncertain,
                            )
                        )
                    continue
            if len(subs) >= 2 or (len(subs) == 1 and is_container):
                parent_desc = topic.description or f"Subtopics: {', '.join(subs)}"
                normalized.append(
                    TopicExtraction(
                        title=topic.title,
                        order=len(normalized) + 1,
                        description=parent_desc,
                        subtopics=[],
                        source_page=topic.source_page,
                        source_excerpt=topic.source_excerpt,
                        uncertain=topic.uncertain,
                    )
                )
                for sub in subs:
                    normalized.append(
                        TopicExtraction(
                            title=sub,
                            order=len(normalized) + 1,
                            description=f"Part of {topic.title}",
                            subtopics=[],
                            source_page=topic.source_page,
                            source_excerpt=topic.source_excerpt,
                            uncertain=topic.uncertain,
                        )
                    )
            else:
                if subs and not topic.description:
                    topic.description = f"Subtopics: {', '.join(subs)}"
                topic.order = len(normalized) + 1
                normalized.append(topic)
        unit.topics = normalized
    return result
