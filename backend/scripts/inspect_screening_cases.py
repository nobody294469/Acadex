import json

with open('backend/evaluations/datasets/academic_corpus_v1.json', 'r', encoding='utf-8') as f:
    cases = json.load(f)

screening_ids = ['MATH-STD-005', 'DAA-STD-003', 'DAA-NUM-002', 'MATH-STD-004', 'DAA-ADV-006', 'MATH-NUM-002']
for c in cases:
    if c['case_id'] in screening_ids:
        print('='*60)
        print(f"ID: {c['case_id']} | Subject: {c['subject']} | Task: {c['task_category']} | Type: {c['case_type']}")
        print(f"Description: {c['description']}")
        print(f"System Prompt: {c['system_prompt'][:100]}")
        print(f"User Prompt: {c['user_prompt']}")
        gt = c['ground_truth']
        print(f"Ground Truth:")
        print(f"  Numerical: {gt.get('numerical_value')} (units: {gt.get('units')}, tol: {gt.get('numerical_tolerance')})")
        print(f"  Valid Question: {gt.get('is_valid_question')}")
        print(f"  Expected Failure Gate: {gt.get('expected_failure_gate')}")
        print(f"  Required Keywords: {gt.get('required_keywords')}")
        print(f"  Intermediate Reasoning: {gt.get('intermediate_reasoning_steps')}")
        print(f"  Acceptable Alternatives: {gt.get('acceptable_alternatives')}")
        print(f"  Manual Review Status: {gt.get('manual_review_status')}")
