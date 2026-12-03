import asyncio

from app.schemas.study_guide import StudyGuideSectionContent
from app.services.llm_client import MockLLMClient


def test_fractional_knapsack_mock_uses_greedy_ratio_not_dp():
    client = MockLLMClient()
    prompt = (
        "Generate a study guide section.\n"
        "Unit Title: Unit II — Greedy Technique\n"
        "Study Purpose: exam_prep\n"
        "Detail Level: standard\n"
        "Topics:\n"
        "- [Topic ID 101] Fractional Knapsack Problem\n"
        "- [Topic ID 102] 0/1 Knapsack Problem\n"
    )
    res = asyncio.run(
        client.generate_structured(
            system_prompt="study_guide_section",
            user_prompt=prompt,
            response_schema=StudyGuideSectionContent,
        )
    )
    blocks = {b.topic_id: b for b in res.topic_blocks}

    frac = blocks[101]
    frac_text = " ".join(frac.formulas + frac.examples).lower()
    assert "p_i / w_i" in frac_text
    assert "o(n log n)" in frac_text
    assert "dp[i][w]" not in frac_text
    assert "o(nw)" not in frac_text

    zero_one = blocks[102]
    zero_one_text = " ".join(zero_one.formulas + zero_one.examples).lower()
    assert "dp[i][w]" in zero_one_text
    assert "o(nw)" in zero_one_text
