import time
from fastapi.testclient import TestClient

from app.main import app


def test_recommend_format_http_all_scopes_and_auth():
    client = TestClient(app)
    reg = client.post(
        "/api/auth/register",
        json={
            "email": f"vr_fix_{int(time.time() * 1000)}@ex.edu",
            "password": "Password123!",
            "full_name": "VR Fix",
        },
    )
    assert reg.status_code in (200, 201)
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    sub = client.post("/api/subjects", json={"name": "Design and Analysis of Algorithms"}, headers=h).json()
    sid = sub["id"]
    u = client.post(f"/api/subjects/{sid}/units", json={"title": "Unit II — Greedy Technique"}, headers=h).json()
    uid = u["id"]
    t1 = client.post(f"/api/units/{uid}/topics", json={"title": "Fractional Knapsack Problem"}, headers=h).json()
    tid = t1["id"]

    for body in (
        {"subject_id": sid, "scope_type": "unit", "unit_id": uid, "topic_ids": []},
        {"subject_id": sid, "scope_type": "topic", "topic_ids": [tid]},
        {"subject_id": sid, "scope_type": "multi_topic", "topic_ids": [tid]},
        {"subject_id": sid, "scope_type": "subject", "topic_ids": []},
    ):
        res = client.post("/api/visual-revisions/recommend-format", json=body, headers=h)
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["recommended_format"] in (
            "quick_infographic",
            "handwritten_sheet",
            "mind_map",
            "flowchart",
            "formula_sheet",
            "comparison_sheet",
            "solved_example",
            "exam_ready_sheet",
        )

    bad = client.post(
        "/api/visual-revisions/recommend-format",
        json={"subject_id": sid, "scope_type": "invalid_scope", "topic_ids": []},
        headers=h,
    )
    assert bad.status_code == 422

    # Unauthorized subject ID
    other = client.post(
        "/api/auth/register",
        json={
            "email": f"vr_other_{int(time.time() * 1000)}@ex.edu",
            "password": "Password123!",
            "full_name": "Other",
        },
    )
    h2 = {"Authorization": f"Bearer {other.json()['access_token']}"}
    unauth = client.post(
        "/api/visual-revisions/recommend-format",
        json={"subject_id": sid, "scope_type": "unit", "unit_id": uid, "topic_ids": []},
        headers=h2,
    )
    assert unauth.status_code in (403, 404)


def test_greedy_visual_generation_matches_format_and_content():
    client = TestClient(app)
    reg = client.post(
        "/api/auth/register",
        json={
            "email": f"vr_greedy_{int(time.time() * 1000)}@ex.edu",
            "password": "Password123!",
            "full_name": "VR Greedy",
        },
    )
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    sub = client.post("/api/subjects", json={"name": "Design and Analysis of Algorithms"}, headers=h).json()
    sid = sub["id"]
    u = client.post(f"/api/subjects/{sid}/units", json={"title": "Unit II — Greedy Technique"}, headers=h).json()
    uid = u["id"]
    client.post(f"/api/units/{uid}/topics", json={"title": "Fractional Knapsack Problem"}, headers=h)
    client.post(f"/api/units/{uid}/topics", json={"title": "Minimum Spanning Trees (Prim's & Kruskal's)"}, headers=h)

    gen = client.post(
        "/api/visual-revisions/generate",
        json={"subject_id": sid, "scope_type": "unit", "unit_id": uid, "visual_format": "auto"},
        headers=h,
    )
    assert gen.status_code == 200, gen.text
    vr = gen.json()
    assert vr["visual_format"] == vr["content"]["visual_format"] == "solved_example"
    body = str(vr["content"]).lower()
    assert "greedy-choice" in body
    assert "fractional knapsack" in body
    assert "fibonacci" not in body
