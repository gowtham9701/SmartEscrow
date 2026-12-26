from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.marketplace import db

with patch("app.marketplace.seed.seed_if_empty"):
    from app.api.marketplace import get_current_user, router
    from app.marketplace import store


def test_wallet_pending_escrow_response_tracks_payment_lifecycle(monkeypatch):
    user = {"id": "contributor", "role": "contributor"}
    wallet = {
        "id": "wallet", "user_id": user["id"], "available_balance": 75,
        "blocked_balance": 19, "staked_balance": 4, "currency": "USD",
    }
    payments = [
        {"id": "older", "contributor_id": user["id"], "status": "in_escrow", "amount_usd": 2720},
        {"id": "new", "contributor_id": user["id"], "status": "in_escrow", "amount_usd": 140},
        {"id": "disputed", "contributor_id": user["id"], "status": "disputed_hold", "amount_usd": 20},
        {"id": "small-1", "contributor_id": user["id"], "status": "in_escrow", "amount_usd": 0.1},
        {"id": "small-2", "contributor_id": user["id"], "status": "in_escrow", "amount_usd": 0.2},
        {"id": "other", "contributor_id": "someone-else", "client_id": user["id"],
         "status": "in_escrow", "amount_usd": 500},
        *[
            {"id": status, "contributor_id": user["id"], "status": status, "amount_usd": 1000}
            for status in ("completed", "refunded", "split")
        ],
    ]
    holds = [{"id": "hold", "contributor_id": user["id"], "status": "held", "amount_usd": 2720}]
    records = {"payment": payments, "escrow_hold": holds}
    monkeypatch.setattr(
        db, "op_find",
        lambda kind, **filters: [
            item for item in records.get(kind, [])
            if all(item.get(key) == value for key, value in filters.items())
        ],
    )
    monkeypatch.setattr(db, "op_one", lambda kind, **filters: wallet if kind == "wallet" else None)
    monkeypatch.setattr(db, "op_update", Mock(side_effect=AssertionError("unexpected write")))
    monkeypatch.setattr(db, "op_insert", Mock(side_effect=AssertionError("unexpected write")))

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as client:
        def summary():
            response = client.get("/api/v1/market/wallet")
            assert response.status_code == 200
            return response.json()

        data = summary()
        assert data["pending_escrow_usd"] == 2880.3
        assert data["wallet"] == wallet
        assert data["transactions"] == []
        assert data["payment_methods"] == []
        assert data["stakes"] == []

        payments[1]["status"] = "completed"
        assert summary()["pending_escrow_usd"] == 2740.3
        payments[2]["status"] = "refunded"
        assert summary()["pending_escrow_usd"] == 2720.3
        payments[0]["status"] = "split"
        assert summary()["pending_escrow_usd"] == 0.3
        payments[3]["status"] = payments[4]["status"] = "completed"
        assert summary()["pending_escrow_usd"] == 0
        assert summary()["wallet"]["blocked_balance"] == 19
