from typing import Dict, List
from app.schemas.syllabus import SyllabusExtractionResult


def evaluate_syllabus_extraction(
    result: SyllabusExtractionResult,
    expected_units: List[str],
    required_notations: List[str],
    forbidden_theory_terms: List[str],
) -> Dict:
    """Computes deterministic offline extraction metrics against synthetic reference expectations.
    Does not claim universal live model accuracy.
    """
    extracted_unit_titles = [u.title for u in result.units]
    all_theory_text = " ".join(
        [u.title for u in result.units] + [t.title for u in result.units for t in u.topics]
    )

    unit_count_match = len(extracted_unit_titles) == len(expected_units)
    matched_units = sum(
        1 for exp, act in zip(expected_units, extracted_unit_titles)
        if exp.lower() == act.lower() or exp.split(":", 1)[-1].strip().lower() in act.lower()
    )
    boundary_accuracy = round(matched_units / max(1, len(expected_units)), 3)

    preserved_notations = [n for n in required_notations if n in all_theory_text]
    missing_notations = [n for n in required_notations if n not in all_theory_text]

    contaminated_terms = [f for f in forbidden_theory_terms if f.lower() in all_theory_text.lower()]

    return {
        "expected_unit_count": len(expected_units),
        "extracted_unit_count": len(extracted_unit_titles),
        "unit_count_match": unit_count_match,
        "boundary_accuracy": boundary_accuracy,
        "preserved_notations": preserved_notations,
        "missing_notations": missing_notations,
        "notation_preservation_rate": round(len(preserved_notations) / max(1, len(required_notations)), 3),
        "contaminated_terms": contaminated_terms,
        "supplementary_contamination": len(contaminated_terms) > 0,
        "supplementary_sections_count": len(result.supplementary_sections),
        "detected_subjects_count": len(result.detected_subjects),
    }
