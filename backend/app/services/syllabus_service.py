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

    if seg.supplementary_sections:
        merged_supp: list[SupplementarySection] = []
        seen_supp: set[tuple[str, str]] = set()
        for s in (result.supplementary_sections or []):
            key = (s.section_type.strip().lower(), s.title.strip().lower())
            if key not in seen_supp:
                seen_supp.add(key)
                merged_supp.append(s)
        for s_dict in seg.supplementary_sections:
            s_obj = SupplementarySection.model_validate(s_dict)
            key = (s_obj.section_type.strip().lower(), s_obj.title.strip().lower())
            if key not in seen_supp:
                seen_supp.add(key)
                merged_supp.append(s_obj)
        result.supplementary_sections = merged_supp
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


def _expand_paired_topic_title(title: str) -> list[str]:
    """Splits paired plural topic phrases like 'Closest-Pair and Convex-Hull Problems'
    into ['Closest-Pair Problem', 'Convex-Hull Problem'] without touching single concepts.
    """
    import re
    m = re.match(
        r"^([A-Za-z0-9\-]+(?:\s+[A-Za-z0-9\-]+)?)\s+and\s+([A-Za-z0-9\-]+(?:\s+[A-Za-z0-9\-]+)?)\s+(Problems|Algorithms)$",
        title.strip(),
    )
    if m:
        singular = "Problem" if m.group(3).lower() == "problems" else "Algorithm"
        return [f"{m.group(1).strip()} {singular}", f"{m.group(2).strip()} {singular}"]
    return [title]


def _is_redundant_paradigm_parent(parent_title: str, first_sub: str, unit_title: str) -> bool:
    """True when parent_title is just a bare paradigm header (e.g. 'Greedy Method',
    'Dynamic Programming Strategy', 'Backtracking Strategy') and first_sub is 'General strategy'
    or repeats the paradigm name.
    """
    p_low = parent_title.lower().strip()
    s_low = first_sub.lower().strip()
    u_low = unit_title.lower().strip()
    if "general strategy" in s_low:
        return True
    bare_headers = {
        "greedy method",
        "greedy technique",
        "dynamic programming",
        "dynamic programming strategy",
        "backtracking",
        "backtracking strategy",
        "branch and bound",
        "branch and bound strategy",
        "divide and conquer",
        "brute force",
    }
    return p_low in bare_headers or p_low in u_low


def normalize_extraction_subtopics(result: SyllabusExtractionResult) -> SyllabusExtractionResult:
    """Deterministically promotes multi-item or strategy-container subtopics into unit-scoped
    topics so individual algorithms (e.g. 0/1 Knapsack, Floyd's, Prim's, Master's theorem)
    can be selected independently in Learn, Notes, Tests, and TopicProgress without merging
    across units or emitting redundant paradigm headers.
    """
    for u_idx, unit in enumerate(result.units):
        unit.order = u_idx + 1
        unit.title = unit.title.strip()
        normalized: list[TopicExtraction] = []
        seen_titles: set[str] = set()

        def _append_topic(t_title: str, desc: Optional[str], src_page: Optional[int], src_excerpt: Optional[str], uncertain: bool) -> None:
            for expanded in _expand_paired_topic_title(t_title):
                key = expanded.strip().lower()
                if key and key not in seen_titles:
                    seen_titles.add(key)
                    normalized.append(
                        TopicExtraction(
                            title=expanded,
                            order=len(normalized) + 1,
                            description=desc,
                            subtopics=[],
                            source_page=src_page,
                            source_excerpt=src_excerpt,
                            uncertain=uncertain,
                        )
                    )

        for topic in unit.topics:
            topic.title = normalize_topic_title(topic.title)
            subs = [normalize_topic_title(s) for s in (topic.subtopics or []) if s and s.strip()]
            is_container = any(p in topic.title.lower() for p in _CONTAINER_PREFIXES)
            if not subs and len(topic.title) > 75 and ("," in topic.title or ";" in topic.title):
                split_items = split_comma_separated_topics(topic.title)
                if len(split_items) > 1:
                    for item in split_items:
                        _append_topic(item, topic.description, topic.source_page, topic.source_excerpt or topic.title[:240], topic.uncertain)
                    continue
            if len(subs) >= 2 or (len(subs) == 1 and is_container):
                if _is_redundant_paradigm_parent(topic.title, subs[0], unit.title):
                    first_sub = subs[0]
                    if topic.title.split()[0].lower() not in first_sub.lower():
                        first_sub = f"{topic.title}: {first_sub}"
                    _append_topic(first_sub, topic.description, topic.source_page, topic.source_excerpt, topic.uncertain)
                    for sub in subs[1:]:
                        _append_topic(sub, f"Part of {topic.title}", topic.source_page, topic.source_excerpt, topic.uncertain)
                    continue
                parent_desc = topic.description or f"Subtopics: {', '.join(subs)}"
                _append_topic(topic.title, parent_desc, topic.source_page, topic.source_excerpt, topic.uncertain)
                for sub in subs:
                    _append_topic(sub, f"Part of {topic.title}", topic.source_page, topic.source_excerpt, topic.uncertain)
            else:
                desc = topic.description or (f"Subtopics: {', '.join(subs)}" if subs else None)
                _append_topic(topic.title, desc, topic.source_page, topic.source_excerpt, topic.uncertain)

        deduped: list[TopicExtraction] = []
        i = 0
        while i < len(normalized):
            curr = normalized[i]
            if i + 1 < len(normalized):
                nxt = normalized[i + 1]
                if _is_redundant_paradigm_parent(curr.title, nxt.title, unit.title) and "general strategy" in nxt.title.lower():
                    merged_title = (
                        nxt.title
                        if curr.title.split()[0].lower() in nxt.title.lower()
                        else f"{curr.title}: {nxt.title}"
                    )
                    deduped.append(
                        TopicExtraction(
                            title=merged_title,
                            order=len(deduped) + 1,
                            description=nxt.description or curr.description,
                            subtopics=[],
                            source_page=nxt.source_page or curr.source_page,
                            source_excerpt=nxt.source_excerpt or curr.source_excerpt,
                            uncertain=curr.uncertain or nxt.uncertain,
                        )
                    )
                    i += 2
                    continue
            curr.order = len(deduped) + 1
            deduped.append(curr)
            i += 1
        unit.topics = deduped
    return result
