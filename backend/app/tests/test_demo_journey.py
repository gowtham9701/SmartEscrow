"""End-to-end marketplace API test, using only an explicit disposable database."""

import os
import uuid

import pytest

if os.environ.get("DATABASE_URL") != "postgresql+asyncpg://demo_user@127.0.0.1:55478/demo_test":
    pytest.skip("Requires the isolated local demo_test database", allow_module_level=True)

from fastapi.testclient import TestClient

from app.main import app


def test_hiring_and_simulated_escrow_journey():
    with TestClient(app) as api:
        def login(identifier):
            response = api.post(
                "/api/v1/market/auth/login",
                json={"identifier": identifier, "password": "Password123!"},
            )
            assert response.status_code == 200, response.text
            return {"Authorization": f"Bearer {response.json()['access_token']}"}

        client = login("client@apexlabs.io")
        contributor = login("ava.chen@smartescrow.io")
        for headers in (client, contributor):
            assert api.get("/api/v1/market/dashboard", headers=headers).status_code == 200

        title = f"Demo Python Engineer {uuid.uuid4().hex[:8]}"
        created = api.post(
            "/api/v1/market/jobs",
            headers=client,
            json={
                "title": title,
                "description": "Build and test a Python and React demo application.",
                "skills_required": ["Python", "React"],
            },
        )
        assert created.status_code == 200, created.text
        job_id = created.json()["id"]
        jobs = api.get("/api/v1/market/jobs", params={"search": title}).json()["jobs"]
        assert any(job["id"] == job_id for job in jobs)
        talent = api.get("/api/v1/market/talent", params={"search": "Ava Chen"}).json()["talent"]
        assert any(user["full_name"] == "Ava Chen" for user in talent)

        applied = api.post(
            f"/api/v1/market/jobs/{job_id}/apply",
            headers=contributor,
            json={"proposed_hourly_rate": 70, "cover_letter": "I can deliver this demo."},
        )
        assert applied.status_code == 200, applied.text
        application_id = applied.json()["id"]
        applications = api.get("/api/v1/market/applications", headers=client).json()["applications"]
        assert any(item["id"] == application_id for item in applications)
        hired = api.patch(
            f"/api/v1/market/applications/{application_id}",
            headers=client,
            json={"status": "hired"},
        )
        assert hired.status_code == 200, hired.text
        engagements = api.get("/api/v1/market/engagements", headers=contributor).json()["engagements"]
        engagement_id = next(item["id"] for item in engagements if item["job_id"] == job_id)

        client_before = api.get("/api/v1/market/wallet", headers=client).json()["wallet"]
        contributor_before = api.get("/api/v1/market/wallet", headers=contributor).json()
        funded = api.post(
            f"/api/v1/market/engagements/{engagement_id}/fund-escrow",
            headers=client,
            json={"hours": 2},
        )
        assert funded.status_code == 200, funded.text
        assert funded.json()["escrow_held"] == 140
        hours = api.post(
            f"/api/v1/market/engagements/{engagement_id}/log-hours",
            headers=contributor,
            json={"hours": 2, "note": "Demo delivery"},
        )
        assert hours.status_code == 200, hours.text
        assert hours.json()["hours_logged"] == 2
        client_held = api.get("/api/v1/market/wallet", headers=client).json()["wallet"]
        assert client_held["available_balance"] == client_before["available_balance"] - 140
        assert client_held["blocked_balance"] == client_before["blocked_balance"] + 140
        contributor_held = api.get("/api/v1/market/wallet", headers=contributor).json()
        assert contributor_held["pending_escrow_usd"] == contributor_before["pending_escrow_usd"] + 140

        payments = api.get("/api/v1/market/payments", headers=client).json()["payments"]
        payment = next(item for item in payments if item["engagement_id"] == engagement_id)
        assert payment["status"] == "in_escrow"
        released = api.post(f"/api/v1/market/payments/{payment['id']}/release", headers=client)
        assert released.status_code == 200, released.text
        assert released.json()["status"] == "completed"
        client_after = api.get("/api/v1/market/wallet", headers=client).json()["wallet"]
        contributor_after = api.get("/api/v1/market/wallet", headers=contributor).json()
        assert client_after["blocked_balance"] == client_before["blocked_balance"]
        assert contributor_after["wallet"]["available_balance"] == contributor_before["wallet"]["available_balance"] + 140
        assert contributor_after["pending_escrow_usd"] == contributor_before["pending_escrow_usd"]
