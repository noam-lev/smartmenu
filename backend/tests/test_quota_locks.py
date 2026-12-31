"""Parallel requests cannot slip past a quota, and restaurant image uploads are capped."""

from __future__ import annotations

import asyncio

from api.routes import owner
from services.translation_quota import TranslationLimitError, reserve_translation_units

from tests.conftest import OWNER_A


class SlowLimits:
    """Yields between the count and the insert, as a real database call would."""

    def __init__(self) -> None:
        self.rows = 0

    async def overrides(self) -> dict:
        return {"free": {"max_translations": 10}}

    async def translation_units_used(self, kind: str) -> int:
        used = self.rows
        await asyncio.sleep(0.01)
        return used

    async def record_translation_units(self, kind: str, units: int, user_id: str | None) -> list[int]:
        self.rows += units
        return []


def test_parallel_translations_stop_at_the_cap() -> None:
    limits = SlowLimits()

    async def run() -> list:
        return await asyncio.gather(
            *(reserve_translation_units(limits, kind="translate:x", units=3, plan_tier="free", user_id=None) for _ in range(8)),
            return_exceptions=True,
        )

    results = asyncio.run(run())
    assert limits.rows == 9
    assert sum(isinstance(r, TranslationLimitError) for r in results) == 5


def test_restaurant_image_uploads_are_capped_per_day(client, monkeypatch) -> None:
    monkeypatch.setattr(owner, "RESTAURANT_UPLOADS_PER_DAY", 2)
    monkeypatch.setattr(owner, "cloudinary_upload", lambda *a, **k: "https://res.cloudinary.com/x/y.jpg")

    def upload():
        return client.post(
            "/api/owner/alpha/upload-image",
            headers={"Authorization": f"Bearer tok-{OWNER_A}"},
            files={"file": ("a.jpg", b"x", "image/jpeg")},
        )

    assert [upload().status_code for _ in range(3)] == [200, 200, 429]
