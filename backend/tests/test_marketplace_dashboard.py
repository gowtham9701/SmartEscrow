from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.marketplace import db

with patch("app.marketplace.seed.seed_if_empty"):
    from app.api.marketplace import get_current_user, router
    from app.marketplace import store


def test_recommendations_rank_limit_and_fallback(monkeypatch):
    jobs = [
        {"id": "unmatched", "skills_required": ["Go"], "description": ""},
        {"id": "matched", "skills_required": ["Python"], "description": ""},
        *[
            {"id": f"other-{i}", "skills_required": ["Go"], "description": ""}
            for i in range(4)
        ],
    ]
    monkeypatch.setattr(store, "list_jobs", lambda: jobs)
    monkeypatch.setattr(
        store, "get_user",
        lambda uid: {"role": "contributor", "skills": ["python"]} if uid == "contributor"
        else {"role": "client"} if uid == "client" else None,
    )

    recommendations = store.recommend_jobs_for("contributor")
    assert len(recommendations) == 4
    assert recommendations[0]["id"] == "matched"
    assert recommendations[0]["match_score"] > recommendations[1]["match_score"]
    assert store.recommend_jobs_for("contributor", 1) == recommendations[:1]
    assert all("match_score" not in job for job in jobs)
    assert store.recommend_jobs_for("missing", 2) == jobs[:2]
    assert store.recommend_jobs_for("client", 2) == jobs[:2]


def test_contributor_dashboard_and_recommendations_endpoint(monkeypatch):
    user = {"id": "user-1", "role": "contributor", "skills": ["Python"], "full_name": "Test"}
    jobs = [
        {"id": "go", "status": "open", "skills_required": ["Go"], "description": ""},
        {"id": "python", "status": "open", "skills_required": ["Python"], "description": ""},
        {"id": "closed", "status": "closed", "skills_required": ["Python"], "description": ""},
    ]
    wallet = {"id": "wallet-1", "user_id": user["id"], "available_balance": 0}
    monkeypatch.setattr(db, "user_get", lambda uid: user if uid == user["id"] else None)
    monkeypatch.setattr(db, "user_all", lambda: [user])
    monkeypatch.setattr(db, "op_all", lambda kind: jobs if kind == "job" else [])
    monkeypatch.setattr(db, "op_count_by_job", lambda kind: {})
    monkeypatch.setattr(
        db, "op_find",
        lambda kind, **filters: [
            item for item in (jobs if kind == "job" else [])
            if all(item.get(key) == value for key, value in filters.items())
        ],
    )
    monkeypatch.setattr(db, "op_one", lambda kind, **filters: wallet if kind == "wallet" else None)

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as client:
        dashboard = client.get("/api/v1/market/dashboard")
        recommendations = client.get("/api/v1/market/ai/recommend-jobs")

    assert dashboard.status_code == 200
    assert recommendations.status_code == 200
    data = dashboard.json()
    assert data["recommended_jobs"] == recommendations.json()["jobs"]
    assert [job["id"] for job in data["recommended_jobs"]] == ["python", "go"]
    assert data["applications"] == []
    assert data["engagements"] == []
    assert data["payments"] == []
    assert data["resume_insights"] == {"has_resume": False}
    assert data["wallet"]["id"] == wallet["id"]
