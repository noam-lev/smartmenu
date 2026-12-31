"""Invite mail cap and the API docs switch."""

from __future__ import annotations

from api.routes import staff

from tests.conftest import OWNER_A


def test_invite_mails_are_capped_per_restaurant(client, fake_db, monkeypatch):
    monkeypatch.setattr(staff, "INVITES_PER_DAY", 2)
    sent: list[str] = []
    monkeypatch.setattr(staff, "send_staff_invite", lambda settings, *, email, **kw: sent.append(email) or True)
    fake_db.add("subscriptions", id="sub-A", restaurant_id="rest-A", plan_tier="pro", status="active")
    headers = {"Authorization": f"Bearer tok-{OWNER_A}"}
    results = [
        client.post("/api/owner/alpha/staff", json={"email": f"w{i}@example.com"}, headers=headers)
        for i in range(3)
    ]
    # The waiter is still added past the cap; only the mail is not sent (the owner has the link).
    assert [r.status_code for r in results] == [201, 201, 201]
    assert [r.json()["invite_sent"] for r in results] == [True, True, False]
    assert len(sent) == 2
