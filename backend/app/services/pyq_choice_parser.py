"""Deterministic examination choice-rule parser and attainable-marks calculator."""

import re
from typing import Dict, List, Optional, Tuple


_WORD_NUMS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}


def _parse_int_or_word(token: str) -> int:
    t = token.strip().lower()
    return _WORD_NUMS[t] if t in _WORD_NUMS else int(t)


_NUM_TOK = r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
ANY_K_OF_N_RE = re.compile(
    rf"(?:attempt|answer|solve)\s+any\s+{_NUM_TOK}\s+(?:of|out\s+of|from)\s+{_NUM_TOK}",
    re.IGNORECASE,
)
ANY_K_ONLY_RE = re.compile(rf"(?:attempt|answer|solve)\s+any\s+{_NUM_TOK}\b", re.IGNORECASE)
A_COMP_B_OR_C_RE = re.compile(r"a\s+compulsory.*?\bb\s+or\s+c\b", re.IGNORECASE)
OR_ALT_RE = re.compile(r"\bor\b", re.IGNORECASE)


def parse_choice_instruction(instruction: str) -> Tuple[str, Optional[int], Optional[int], bool]:
    """Parses an instruction string into (rule_type, required_count, offered_count, is_ambiguous)."""
    txt = (instruction or "").strip()
    if not txt:
        return "all_compulsory", None, None, False

    m_kn = ANY_K_OF_N_RE.search(txt)
    if m_kn:
        k, n = _parse_int_or_word(m_kn.group(1)), _parse_int_or_word(m_kn.group(2))
        if k > n or k <= 0:
            return "ambiguous", k, n, True
        return "attempt_k_of_n", k, n, False

    if A_COMP_B_OR_C_RE.search(txt):
        return "a_compulsory_b_or_c", 2, 3, False

    if "all" in txt.lower() and "compulsory" in txt.lower():
        return "all_compulsory", None, None, False

    m_k = ANY_K_ONLY_RE.search(txt)
    if m_k:
        k = _parse_int_or_word(m_k.group(1))
        return ("attempt_k_of_n", k, None, True) if k > 0 else ("ambiguous", None, None, True)

    if OR_ALT_RE.search(txt) and ("either" in txt.lower() or "attempt" in txt.lower()):
        return "or_alternative", 1, 2, False

    return "ambiguous", None, None, True


def compute_group_attainable_marks(
    rule_type: str,
    required_count: Optional[int],
    question_marks: List[Optional[float]],
    marks_per_question: Optional[float] = None,
) -> Tuple[Optional[float], float, float]:
    """Computes (attainable_marks, compulsory_marks, optional_marks) for a choice group."""
    known = [m for m in question_marks if m is not None]
    if not known and marks_per_question is None:
        return None, 0.0, 0.0

    if rule_type == "all_compulsory":
        total = sum(known) if len(known) == len(question_marks) else None
        comp = sum(known)
        return total, comp, 0.0

    if rule_type == "attempt_k_of_n" and required_count is not None:
        if marks_per_question is not None:
            att = required_count * marks_per_question
            return att, 0.0, att
        if len(known) == len(question_marks) and len(known) >= required_count:
            # Top-k marks if heterogeneous, or uniform
            att = sum(sorted(known, reverse=True)[:required_count])
            return att, 0.0, att
        return None, 0.0, 0.0

    if rule_type == "or_alternative":
        if marks_per_question is not None:
            return marks_per_question, 0.0, marks_per_question
        if known:
            att = max(known)
            return att, 0.0, att
        return None, 0.0, 0.0

    if rule_type == "a_compulsory_b_or_c":
        if marks_per_question is not None:
            comp = marks_per_question
            opt = marks_per_question
            return comp + opt, comp, opt
        if len(known) >= 2:
            comp = known[0]
            opt = max(known[1:])
            return comp + opt, comp, opt
        return None, 0.0, 0.0

    return None, 0.0, 0.0


def parse_deterministic_questions_from_pages(
    pages: List[Tuple[int, str]],
) -> Tuple[List[dict], List[dict]]:
    """Deterministic parser for exam papers, unit-wise question banks, bulleted lists, and assignments."""
    choice_groups: List[dict] = []
    questions: List[dict] = []

    q_header_re = re.compile(
        r"^\s*(Q\.?\s*\d+\s*\([a-zA-Z0-9]+\)|Q\.?\s*\d+[a-zA-Z]?|\d+\s*[a-zA-Z]?[.)])\s*(.+)$"
    )
    bullet_re = re.compile(r"^\s*[-*\u2022]\s+(.{8,})$")
    marks_re = re.compile(r"[\[(]\s*(\d+(?:\.\d+)?)\s*(?:marks?|m)\s*[\])]", re.IGNORECASE)
    group_instr_re = re.compile(
        r"^\s*(Q\.?\s*\d+|Section\s+[A-Z])\s*(?:[:\-\u2013\u2014]+|\()\s*(.+?(?:attempt|answer|solve|compulsory|or|any\s+\w+).*?)\)?$",
        re.IGNORECASE,
    )
    heading_skip_re = re.compile(
        r"^(?:section|unit\s+\d+|module\s+\d+|part\s+[a-z]|note:|time:|max\s*marks|subject:|resource\s*type:|---\s*(?:begin|end)\s+untrusted)",
        re.IGNORECASE,
    )
    injection_re = re.compile(
        r"(?:ignore\s+(?:all\s+)?previous\s+instructions|system\s+prompt|reveal\s+api|override\s+rules)",
        re.IGNORECASE,
    )
    diag_kw = (
        "following diagram",
        "figure below",
        "shown in fig",
        "given circuit",
        "timing diagram",
        "following matrix",
        "table below",
        "figure on page",
        "attached graph",
    )

    current_group: Optional[dict] = None
    bullet_idx = 0
    for page_num, text in pages:
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or injection_re.search(line):
                continue
            if line.startswith("--- BEGIN UNTRUSTED") or line.startswith("--- END UNTRUSTED") or line.startswith("Subject:") or line.startswith("Resource Type:"):
                continue

            gm = group_instr_re.match(line)
            if gm:
                g_label = gm.group(1).strip()
                instr = gm.group(2).strip()
                r_type, req_c, off_c, is_amb = parse_choice_instruction(instr)
                m_marks = marks_re.search(instr)
                mpq = float(m_marks.group(1)) if m_marks else None
                current_group = {
                    "group_label": g_label,
                    "instruction_text": instr,
                    "rule_type": r_type,
                    "required_count": req_c,
                    "offered_count": off_c,
                    "marks_per_question": mpq,
                    "is_ambiguous": is_amb,
                }
                choice_groups.append(current_group)
                continue

            qm = q_header_re.match(line)
            bm = None if qm else bullet_re.match(line)
            if qm or bm:
                if qm:
                    q_num = qm.group(1).strip().rstrip(".)")
                    q_body = qm.group(2).strip()
                else:
                    bullet_idx += 1
                    q_num = f"Q{len(questions) + 1}"
                    q_body = bm.group(1).strip()  # type: ignore[union-attr]
                m_marks = marks_re.search(q_body)
                marks = float(m_marks.group(1)) if m_marks else (current_group["marks_per_question"] if current_group else None)
                q_lower = q_body.lower()
                q_type = "numerical" if any(k in q_lower for k in ("calculate", "compute", "find the value", "weights", "capacity", "recurrence", "solve")) else (
                    "comparison" if ("compare" in q_lower or "differentiate" in q_lower or " vs " in q_lower) else (
                        "long_answer" if (marks is not None and marks >= 8) else "short_answer"
                    )
                )
                has_diag = any(k in q_lower for k in diag_kw)
                is_comp = current_group["rule_type"] == "all_compulsory" if current_group else True
                questions.append({
                    "question_number": q_num,
                    "parent_question_number": current_group["group_label"] if current_group else None,
                    "original_text": q_body,
                    "marks": marks,
                    "source_page": page_num,
                    "source_excerpt": line[:240],
                    "question_type": q_type,
                    "is_compulsory": is_comp,
                    "choice_group_label": current_group["group_label"] if current_group else None,
                    "has_diagram_dependency": has_diag,
                    "extraction_confidence": "high" if marks is not None else "medium",
                })
            elif questions and not heading_skip_re.match(line):
                # Append continuation line across page/line boundaries
                questions[-1]["original_text"] += " " + line
                low_cont = line.lower()
                if any(k in low_cont for k in diag_kw):
                    questions[-1]["has_diagram_dependency"] = True
                if questions[-1]["question_type"] == "short_answer" and any(k in low_cont for k in ("calculate", "compute", "capacity", "weights")):
                    questions[-1]["question_type"] = "numerical"
                if questions[-1]["marks"] is None:
                    m_cont = marks_re.search(line)
                    if m_cont:
                        questions[-1]["marks"] = float(m_cont.group(1))
                        questions[-1]["extraction_confidence"] = "high"

    if not questions:
        # Question Bank fallback: extract unnumbered lines under UNIT/Module/Topic headings
        unit_heading_re = re.compile(r"^(?:unit|module|chapter)\s*[-:]?\s*(\d+|[ivxlcdm]+)\b[:\-\s]*(.*)$", re.IGNORECASE)
        meta_skip_re = re.compile(
            r"^(?:page\s+\d+|course\s+(?:code|name|title)|subject|semester|total\s+marks|time\s*:|note\s*:|instructions?\s*:|question\s+bank)\b",
            re.IGNORECASE,
        )
        current_unit_hint: Optional[str] = None
        saw_unit_heading = False
        candidate_lines: List[Tuple[int, str, Optional[str]]] = []
        for page_num, text in pages:
            for raw_line in text.splitlines():
                line = raw_line.strip()
                if not line or injection_re.search(line):
                    continue
                if line.startswith("--- BEGIN UNTRUSTED") or line.startswith("--- END UNTRUSTED") or line.startswith("Subject:") or line.startswith("Resource Type:"):
                    continue
                um = unit_heading_re.match(line)
                if um:
                    saw_unit_heading = True
                    current_unit_hint = line
                    continue
                if meta_skip_re.match(line) or len(line) < 15:
                    continue
                candidate_lines.append((page_num, line, current_unit_hint))

        if saw_unit_heading and candidate_lines:
            for idx, (page_num, line, u_hint) in enumerate(candidate_lines, 1):
                m_marks = marks_re.search(line)
                marks = float(m_marks.group(1)) if m_marks else None
                q_lower = line.lower()
                q_type = "numerical" if any(k in q_lower for k in ("calculate", "compute", "find the value", "weights", "capacity", "recurrence", "solve")) else (
                    "comparison" if ("compare" in q_lower or "differentiate" in q_lower or " vs " in q_lower) else (
                        "long_answer" if (marks is not None and marks >= 8) else "short_answer"
                    )
                )
                questions.append({
                    "question_number": f"Q{idx}",
                    "parent_question_number": None,
                    "original_text": line,
                    "marks": marks,
                    "source_page": page_num,
                    "source_excerpt": line[:240],
                    "question_type": q_type,
                    "is_compulsory": True,
                    "choice_group_label": u_hint[:80] if u_hint else None,
                    "has_diagram_dependency": any(k in q_lower for k in diag_kw),
                    "extraction_confidence": "high" if marks is not None else "medium",
                })

    return choice_groups, questions
