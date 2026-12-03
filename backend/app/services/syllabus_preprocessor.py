import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# --- Normalization & Safety ---

_INJECTION_PATTERNS = [
    r"(?i)\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?\b",
    r"(?i)\bdisregard\s+(?:all\s+)?(?:previous|prior|above)\b",
    r"(?i)\byou\s+are\s+now\b",
    r"(?i)\bsystem\s*prompt\b",
    r"(?i)\boverride\s+(?:rules|instructions|system)\b",
    r"(?i)\bjailbreak\b",
]


def normalize_unicode_punctuation(text: str) -> str:
    """Normalizes Unicode punctuation variants while preserving math/technical notation."""
    if not text:
        return ""
    replacements = {
        "\u00a0": " ",
        "\u200b": "",
        "\ufeff": "",
        "\u2013": "-",   # en-dash
        "\u2014": " - ", # em-dash
        "\u2212": "-",   # minus sign
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\uff1a": ":",   # full-width colon
        "\u2022": "•",
        "\u25cf": "•",
        "\u25aa": "•",
    }
    out = text
    for src, dst in replacements.items():
        out = out.replace(src, dst)
    out = re.sub(r"[ \t]+", " ", out)
    return out.strip()


def is_prompt_injection_line(line: str) -> bool:
    return any(re.search(pat, line) for pat in _INJECTION_PATTERNS)


def strip_list_prefix(line: str) -> str:
    """Strips list bullets or numbering without damaging technical notation like:
    '0/1 Knapsack', '3-SAT', '2-3-4 Trees', '8085 Microprocessor', '2\'s Complement', '16-bit ADC'.
    """
    s = line.strip()
    # Strip explicit bullet markers
    s = re.sub(r"^(?:[\*\-\•\▪\◦\‣]+)\s+", "", s)
    # Strip numbered list markers like '1. ', '12) ', '(1) ', '(a) ' ONLY when followed by whitespace
    # and NOT part of '0/1', '3-SAT', '2-3-4', '2\'s', '16-bit', '8085'
    s = re.sub(r"^(?:\(\d+\)|\(\s*[a-zA-Z]\s*\)|\d+[\.\)])\s+", "", s)
    return s.strip()


# --- Legacy & Core Section Classification ---

_UNIT_HEADING_RE = re.compile(
    r"^(?:unit|module|chapter|part)\s*(?:-|\s)*(\d+|[ivxlcdm]+)\b[:\s\-\.\|]*(.*)$",
    re.IGNORECASE,
)

_SUPPLEMENTARY_SECTION_PATTERNS: List[Tuple[str, str]] = [
    ("practicals", r"^(?:list\s+of\s+)?(?:practical\s*(?:experiments?|sessions?|works?|section)?|lab(?:oratory)?\s*(?:experiments?|assignments?|work|manual|sessions?|section)?|experiments?)\s*[:\-]?\s*$"),
    ("practicals", r"^(?:list\s+of\s+(?:practical\s+)?experiments?|laboratory\s+assignments?|practical\s+syllabus)\b"),
    ("tutorials", r"^(?:tutorials?|list\s+of\s+tutorials?)\s*[:\-]?\s*$"),
    ("objectives", r"^(?:course\s+objectives?|learning\s+objectives?|objectives?)\s*[:\-]?\s*$"),
    ("outcomes", r"^(?:course\s+outcomes?(?:\s*\(co[s]?\))?|learning\s+outcomes?)\s*[:\-]?\s*$"),
    ("references", r"^(?:text\s*books?|reference\s*books?|references?|suggested\s+readings?|recommended\s+books?)\s*[:\-]?\s*$"),
    ("exam_scheme", r"^(?:teaching\s*(?:&|and)?\s*examination\s*scheme|examination\s*scheme|evaluation\s*scheme|assessment\s*scheme|marking\s*scheme)\b"),
]

_THEORY_START_PATTERNS = [
    r"^(?:theory\s*(?:syllabus|contents?)|course\s*contents?|unit[- ]?wise\s*syllabus|module[- ]?wise\s*syllabus|syllabus\s*contents?|detailed\s*syllabus)\b",
]


def classify_section_heading(line: str) -> Optional[Tuple[str, str]]:
    """Returns (section_type, normalized_title) if `line` starts a major document section."""
    cleaned = normalize_unicode_punctuation(line).rstrip(":").strip()
    if not cleaned or len(cleaned) > 120:
        return None
    for sec_type, pat in _SUPPLEMENTARY_SECTION_PATTERNS:
        if re.search(pat, cleaned, re.IGNORECASE):
            return sec_type, cleaned
    for pat in _THEORY_START_PATTERNS:
        if re.search(pat, cleaned, re.IGNORECASE):
            return "theory_header", cleaned
    return None


def is_document_metadata_header(line: str) -> bool:
    """Detects single-line non-topic document metadata headings."""
    cleaned = normalize_unicode_punctuation(line)
    if not cleaned:
        return True

    header_patterns = [
        r"^(?:section\s*\d*\s*[:\-\.]?\s*(?:topics?|contents?|syllabus|curriculum|theory|practical|laboratory))\b",
        r"^(?:course\s*(?:objectives?|outcomes?|prerequisites?|curriculum|structure|overview))\b",
        r"^(?:text\s*books?|reference\s*books?|references?|recommended\s*readings?)\b",
        r"^(?:teaching\s*scheme|examination\s*scheme|evaluation\s*scheme|marking\s*scheme)\b",
        r"^(?:credits?|hours?(?:\s*\/\s*week)?|total\s*(?:hours|marks))\s*[:\d]",
        r"^(?:page\s*\d+\s*(?:of|\/)\s*\d+)$",
    ]
    return any(re.search(p, cleaned, re.IGNORECASE) for p in header_patterns)


def is_unit_heading(line: str) -> bool:
    """Checks if a line indicates a Unit or Module boundary (supports Arabic & Roman numerals)."""
    cleaned = normalize_unicode_punctuation(line)
    # Strip trailing hours badge like '[06 Hours]' or '(8 Hrs)' for matching check
    m = _UNIT_HEADING_RE.match(cleaned)
    if not m:
        return False
    # Guard against lines like 'Unit step function' or 'Module dependency' where group(1) is empty
    num = m.group(1)
    if not num:
        return False
    # If Roman numeral, ensure it's a valid short Roman numeral (I..XX)
    if not num.isdigit() and not re.match(r"^(?:x{0,2}(?:ix|iv|v?i{0,3}))$", num, re.IGNORECASE):
        return False
    return True


def parse_unit_heading(line: str) -> Optional[Tuple[str, str, Optional[str]]]:
    """Parses `(unit_num, unit_title_without_hours, teaching_hours)` from a unit heading line."""
    cleaned = normalize_unicode_punctuation(line)
    if not is_unit_heading(cleaned):
        return None
    m = _UNIT_HEADING_RE.match(cleaned)
    if not m:
        return None
    num = m.group(1).upper() if not m.group(1).isdigit() else m.group(1)
    rest = (m.group(2) or "").strip()

    hours: Optional[str] = None
    hrs_match = re.search(r"[\[\(]\s*(\d+\s*(?:hours?|hrs?|lectures?))\s*[\]\)]\s*$", rest, re.IGNORECASE)
    if hrs_match:
        hours = hrs_match.group(1).strip()
        rest = rest[: hrs_match.start()].strip(" -:|")

    title = f"Unit {num}: {rest}" if rest else f"Unit {num}"
    return num, title, hours


def should_merge_with_previous(prev: str, curr: str) -> bool:
    """Detects whether `curr` is a line-wrapped continuation of `prev`."""
    if not prev or not curr:
        return False

    if is_unit_heading(curr) or is_unit_heading(prev) or is_document_metadata_header(curr):
        return False
    if classify_section_heading(curr):
        return False

    # Explicit bullet or numbered list item is an independent topic
    if re.match(r"^[\*\-\•]\s+", curr) or re.match(r"^\d+[\.\)]\s+", curr):
        return False

    # Unclosed parentheses or brackets
    if prev.count("(") > prev.count(")") or prev.count("[") > prev.count("]"):
        return True

    # Prev ends with a dangling connector, comma, slash, hyphen, or ampersand
    connector_pattern = r"(?i)(?:\b(?:and|or|of|to|in|for|with|by|from|vs|versus|between|including|the|a|an|such\s+as|into|on)\b|[,/\-&+])$"
    if re.search(connector_pattern, prev.strip()):
        return True

    if re.match(r"^[a-z]", curr):
        return True
    if re.match(r"^[)\]}]", curr):
        return True
    if re.match(r"(?i)^(?:and|or|of|to|in|for|with)\b", curr):
        return True

    # Mid-phrase PDF line wrap: long line ending without terminal punctuation or comma,
    # followed by a non-header continuation (e.g. "... Problems, Exhaustive" + "Search - TSP")
    if (
        len(prev.strip()) >= 45
        and not re.search(r"[.,;:!?)]$", prev.strip())
        and not re.match(r"^[A-Za-z0-9\s\-]{1,35}:", curr)
    ):
        return True

    return False


def unwrap_syllabus_lines(text: str) -> List[str]:
    """Legacy-compatible unwrapper that normalizes punctuation, removes metadata headers,
    and merges line-wrapped phrases.
    """
    raw_lines = [normalize_unicode_punctuation(line) for line in text.splitlines() if line.strip()]
    filtered = [
        line for line in raw_lines
        if not line.startswith("--- PAGE ")
        and not is_prompt_injection_line(line)
        and not is_document_metadata_header(line)
    ]

    joined: List[str] = []
    for line in filtered:
        if joined and should_merge_with_previous(joined[-1], line):
            prev_line = joined[-1]
            if prev_line.endswith("-") and not re.search(r"[0-9A-Za-z]-[0-9A-Za-z]-$", prev_line):
                joined[-1] = prev_line[:-1] + line
            else:
                joined[-1] = prev_line + " " + line
        else:
            joined.append(line)
    return joined


def normalize_topic_title(title: str) -> str:
    """Normalizes whitespace and strips trailing sentence punctuation from a topic title
    without altering technical abbreviations or formulas.
    """
    s = normalize_unicode_punctuation(title)
    s = re.sub(r"\s+", " ", s).strip()
    # Strip trailing commas, semicolons, colons, or stray hyphens
    s = s.rstrip(",;:").strip()
    # Strip trailing period unless it's a known abbreviation
    if s.endswith(".") and not re.search(r"(?i)\b(?:etc|e\.g|i\.e|vs|fig|dr|prof)\.$", s):
        s = s[:-1].strip()
    # Capitalize leading lowercase word unless it's a technical lowercase prefix (e.g. i.e., e.g., p-n, n-bit)
    if s and s[0].islower() and not re.match(r"^(?:e\.g\.|i\.e\.|[a-z]-[a-zA-Z0-9])", s):
        s = s[0].upper() + s[1:]
    return s


def _split_outside_parens(text: str) -> List[str]:
    """Splits text on commas, semicolons, and clear sentence boundaries outside parentheses/brackets,
    while keeping short 'X, Y and Z' adjective lists (e.g. 'best, average and worst-case') intact.
    """
    # Split on clear sentence boundaries (e.g. 'Characteristics of algorithm. Asymptotic analysis...')
    sentences = [s.strip() for s in re.split(r"(?<=[a-z0-9])\.\s+(?=[A-Z])", text) if s.strip()]
    if len(sentences) > 1:
        out: List[str] = []
        for s in sentences:
            out.extend(_split_outside_parens(s))
        return out

    result: List[str] = []
    current_chars: List[str] = []
    depth = 0

    for idx, char in enumerate(text):
        if char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)

        if char in (",", ";") and depth == 0:
            # Guard short inline triad like "best, average and worst-case"
            if char == ",":
                rest_tail = text[idx + 1:].lstrip()
                prev_tail = "".join(current_chars).strip().split()
                if (
                    prev_tail
                    and len(prev_tail[-1]) <= 12
                    and prev_tail[-1][0].islower()
                    and re.match(r"^[a-z][a-z0-9\-]*\s+and\s+[a-z][a-z0-9\-]*", rest_tail)
                ):
                    current_chars.append(char)
                    continue
            token = "".join(current_chars).strip()
            if token:
                result.append(token)
            current_chars = []
        else:
            current_chars.append(char)

    last_token = "".join(current_chars).strip()
    if last_token:
        result.append(last_token)
    return result


def split_comma_separated_topics(line: str) -> List[str]:
    """Splits a line by commas/semicolons outside parentheses/brackets.
    When a line has a short 'Category: item1, item2, ...' prefix and multiple items
    (or exceeds 55 chars / uses semicolons), splits into distinct teachable topics
    while preserving the category context on the first item.
    """
    cleaned = line.strip()
    if ":" in cleaned:
        prefix, _, rest = cleaned.partition(":")
        if len(prefix.strip().split()) <= 6 and rest.strip():
            rest_items = _split_outside_parens(rest)
            if len(rest_items) >= 2 and (len(cleaned) > 55 or len(rest_items) >= 3 or ";" in rest):
                first = normalize_topic_title(f"{prefix.strip()}: {rest_items[0]}")
                others = [normalize_topic_title(item) for item in rest_items[1:] if item.strip()]
                return [t for t in [first, *others] if len(t) >= 2]
            return [normalize_topic_title(cleaned)]

    raw_items = _split_outside_parens(cleaned)
    return [normalize_topic_title(item) for item in raw_items if len(item.strip()) >= 2]


# --- Page-Aware & Section-Aware Segmentation ---

def _parse_page_range_set(page_range: Optional[str]) -> Optional[set[int]]:
    if not page_range or not page_range.strip():
        return None
    pages: set[int] = set()
    for part in page_range.split(","):
        part = part.strip()
        if "-" in part:
            a, _, b = part.partition("-")
            if a.strip().isdigit() and b.strip().isdigit():
                start, end = int(a.strip()), int(b.strip())
                if start <= end:
                    pages.update(range(start, end + 1))
        elif part.isdigit():
            pages.add(int(part))
    return pages or None


def parse_page_lines(raw_text: str, page_range: Optional[str] = None) -> List[Tuple[int, str]]:
    """Splits raw text into `(page_number, normalized_line)` pairs and strips repeated
    page headers/footers and prompt-injection lines.
    """
    allowed_pages = _parse_page_range_set(page_range)
    page_marker_re = re.compile(r"^---\s*PAGE\s+(\d+)\s*---\s*$", re.IGNORECASE)
    page_footer_re = re.compile(r"^(?:page\s+\d+(?:\s+of\s+\d+)?|\d+\s*/\s*\d+)$", re.IGNORECASE)

    raw_pairs: List[Tuple[int, str]] = []
    current_page = 1
    for raw_line in raw_text.splitlines():
        norm = normalize_unicode_punctuation(raw_line)
        if not norm:
            continue
        pm = page_marker_re.match(norm)
        if pm:
            current_page = int(pm.group(1))
            continue
        if allowed_pages is not None and current_page not in allowed_pages:
            continue
        if page_footer_re.match(norm):
            continue
        if is_prompt_injection_line(norm):
            continue
        raw_pairs.append((current_page, norm))

    # Strip lines that repeat verbatim across 2+ distinct pages (e.g. university header/footer)
    line_pages: Dict[str, set[int]] = {}
    for pnum, ln in raw_pairs:
        if len(ln) <= 100 and not is_unit_heading(ln):
            line_pages.setdefault(ln, set()).add(pnum)

    repeated = {ln for ln, pset in line_pages.items() if len(pset) >= 2}
    return [(pnum, ln) for pnum, ln in raw_pairs if ln not in repeated]


_SUBJECT_HEADER_RE = re.compile(
    r"^(?:(?:course|subject)\s*(?:title|name)?\s*[:\-]\s*(.+)|([A-Z]{2,5}\s*-?\s*\d{3,4}[A-Z]?)\s*[:\-]\s*(.+))$",
    re.IGNORECASE,
)
_COURSE_CODE_RE = re.compile(r"\b([A-Z]{2,5}\s*-?\s*\d{3,4}[A-Z]?)\b")


def detect_subject_blocks(page_lines: List[Tuple[int, str]]) -> List[Dict]:
    """Detects distinct subject blocks when a document contains multiple courses."""
    blocks: List[Dict] = []
    current: Optional[Dict] = None

    for pnum, ln in page_lines:
        m = _SUBJECT_HEADER_RE.match(ln)
        if m:
            if m.group(1):
                title = m.group(1).strip()
                code_m = _COURSE_CODE_RE.search(title)
                code = code_m.group(1) if code_m else None
            else:
                code = m.group(2).strip()
                title = m.group(3).strip()

            # Start a new subject block if current already has units or different title/code
            if current is None or current["has_units"] or (
                title.lower() != current["subject_name"].lower()
                and (not code or code != current.get("course_code"))
            ):
                if current is not None:
                    blocks.append(current)
                current = {
                    "subject_name": title,
                    "course_code": code,
                    "start_page": pnum,
                    "end_page": pnum,
                    "lines": [(pnum, ln)],
                    "has_units": False,
                }
                continue

        if current is None:
            current = {
                "subject_name": "Course 1",
                "course_code": None,
                "start_page": pnum,
                "end_page": pnum,
                "lines": [],
                "has_units": False,
            }
        current["end_page"] = pnum
        current["lines"].append((pnum, ln))
        if is_unit_heading(ln):
            current["has_units"] = True

    if current is not None:
        blocks.append(current)

    # Keep only blocks that actually contain units (or if only 1 block total)
    unit_blocks = [b for b in blocks if b["has_units"]]
    return unit_blocks if len(unit_blocks) > 1 else blocks[:1]


@dataclass
class SegmentedSyllabus:
    subject_name: Optional[str] = None
    course_code: Optional[str] = None
    description: Optional[str] = None
    teaching_hours: Optional[str] = None
    theory_lines: List[Tuple[int, str]] = field(default_factory=list)
    supplementary_sections: List[Dict] = field(default_factory=list)
    detected_subjects: List[Dict] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def segment_syllabus_document(
    raw_text: str,
    subject_hint: Optional[str] = None,
    page_range: Optional[str] = None,
) -> SegmentedSyllabus:
    """Segments a raw syllabus into metadata, clean theory lines, supplementary sections,
    and optional multi-subject candidates.
    """
    seg = SegmentedSyllabus()
    page_lines = parse_page_lines(raw_text, page_range=page_range)
    if not page_lines:
        seg.warnings.append("No readable text lines remained after filtering headers/footers.")
        return seg

    # Multi-subject detection (when no page_range already narrows it)
    subject_blocks = detect_subject_blocks(page_lines)
    if len(subject_blocks) > 1:
        for blk in subject_blocks:
            seg.detected_subjects.append({
                "subject_name": blk["subject_name"],
                "course_code": blk.get("course_code"),
                "start_page": blk["start_page"],
                "end_page": blk["end_page"],
                "excerpt": " ".join(x[1] for x in blk["lines"][:4])[:220],
                "raw_text": "\n".join(x[1] for x in blk["lines"]),
            })

        chosen_block = None
        if subject_hint and subject_hint.strip():
            hint_low = subject_hint.strip().lower()
            for blk in subject_blocks:
                if hint_low in blk["subject_name"].lower() or (
                    blk.get("course_code") and hint_low in blk["course_code"].lower()
                ):
                    chosen_block = blk
                    break

        if chosen_block is None:
            chosen_block = subject_blocks[0]
            seg.warnings.append(
                f"Detected {len(subject_blocks)} subjects in document; showing '{chosen_block['subject_name']}'. "
                "Select the intended subject or specify a page range."
            )
        page_lines = chosen_block["lines"]
        seg.subject_name = chosen_block["subject_name"]
        seg.course_code = chosen_block.get("course_code")

    # Section-aware pass
    current_mode = "preamble"  # preamble | theory | supplementary
    current_supp: Optional[Dict] = None
    seen_theory_unit = False

    for pnum, ln in page_lines:
        # Extract metadata from preamble/early lines
        code_m = re.match(r"^(?:course|subject)\s*code\s*[:\-]\s*(.+)$", ln, re.IGNORECASE)
        if code_m and not seg.course_code:
            seg.course_code = code_m.group(1).strip()
            continue

        title_m = re.match(r"^(?:course|subject)\s*(?:title|name)\s*[:\-]\s*(.+)$", ln, re.IGNORECASE)
        if title_m and not seg.subject_name:
            seg.subject_name = title_m.group(1).strip()
            continue

        hrs_m = re.match(r"^(?:teaching\s*hours?|total\s*hours?|credits?)\s*[:\-]\s*(.+)$", ln, re.IGNORECASE)
        if hrs_m and not seg.teaching_hours:
            seg.teaching_hours = hrs_m.group(1).strip()
            continue

        # Check explicit section heading
        sec = classify_section_heading(ln)
        if sec:
            sec_type, sec_title = sec
            if sec_type == "theory_header":
                if current_supp:
                    seg.supplementary_sections.append(current_supp)
                    current_supp = None
                current_mode = "theory"
                continue
            else:
                if current_supp:
                    seg.supplementary_sections.append(current_supp)
                current_supp = {
                    "section_type": sec_type,
                    "title": sec_title,
                    "items": [],
                    "source_page": pnum,
                }
                current_mode = "supplementary"
                continue

        # Unit heading always switches into theory mode (unless explicitly inside references)
        if is_unit_heading(ln) and (current_mode != "supplementary" or not seen_theory_unit):
            if current_supp:
                seg.supplementary_sections.append(current_supp)
                current_supp = None
            current_mode = "theory"
            seen_theory_unit = True
            seg.theory_lines.append((pnum, ln))
            continue

        if current_mode == "supplementary" and current_supp is not None:
            cleaned_item = strip_list_prefix(ln)
            if cleaned_item:
                current_supp["items"].append(cleaned_item)
        elif current_mode == "theory":
            if not is_document_metadata_header(ln):
                seg.theory_lines.append((pnum, ln))
        else:
            # Preamble before any section header: keep only if it doesn't look like scheme/credits
            if not is_document_metadata_header(ln):
                seg.theory_lines.append((pnum, ln))

    if current_supp:
        seg.supplementary_sections.append(current_supp)

    if subject_hint and subject_hint.strip():
        seg.subject_name = subject_hint.strip()

    return seg


def parse_theory_units_deterministic(theory_lines: List[Tuple[int, str]]) -> List[Dict]:
    """Parses clean `(page, line)` theory lines into structured units and topics,
    preserving multiline continuation, academic notation, and source page references.
    """
    # Step 1: Unwrap wrapped lines while preserving page of first line
    unwrapped: List[Tuple[int, str]] = []
    for pnum, ln in theory_lines:
        if unwrapped and should_merge_with_previous(unwrapped[-1][1], ln):
            prev_p, prev_ln = unwrapped[-1]
            if prev_ln.endswith("-") and not re.search(r"[0-9A-Za-z]-[0-9A-Za-z]-$", prev_ln):
                unwrapped[-1] = (prev_p, prev_ln[:-1] + ln)
            else:
                unwrapped[-1] = (prev_p, prev_ln + " " + ln)
        else:
            unwrapped.append((pnum, ln))

    units: List[Dict] = []
    current_unit: Optional[Dict] = None

    for pnum, ln in unwrapped:
        parsed_u = parse_unit_heading(ln)
        if parsed_u:
            if current_unit is not None:
                units.append(current_unit)
            _num, utitle, uhours = parsed_u
            current_unit = {
                "title": utitle[:255],
                "order": len(units) + 1,
                "teaching_hours": uhours,
                "source_page": pnum,
                "uncertain": False,
                "topics": [],
            }
            continue

        if current_unit is None:
            continue

        topic_text = strip_list_prefix(ln)
        if not topic_text or len(topic_text) < 2:
            continue

        sub_topics = split_comma_separated_topics(topic_text)
        items = sub_topics if (len(sub_topics) > 1 and all(len(st) >= 2 for st in sub_topics)) else [topic_text]
        for item in items:
            clean_item = normalize_topic_title(strip_list_prefix(item))
            if len(clean_item) >= 2:
                current_unit["topics"].append({
                    "title": clean_item[:255],
                    "order": len(current_unit["topics"]) + 1,
                    "source_page": pnum,
                    "source_excerpt": ln[:240],
                    "uncertain": False,
                })

    if current_unit is not None:
        units.append(current_unit)

    return units
