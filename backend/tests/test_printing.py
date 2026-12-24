from __future__ import annotations

import base64
import io

import pytest
from PIL import Image

from db.stores import platform_flags
from services.printing.epson import raster
from services.printing.ticket import render_ticket, ticket_rows
from tests.conftest import OWNER_A, OWNER_B, auth
from tests.fakes import FakeSupabase

ORDER = {
    "display_number": 7, "table_number": 3, "source": "table", "guest_label": None,
    "created_at": "2026-12-22T12:00:00+00:00", "notes": "בלי בצל בבקשה " * 6,
    "lines": [{"quantity": 2, "name_snapshot": "חומוס", "variant_name": None,
               "modifier_snapshot": [{"name": "טחינה"}], "notes": None}],
}


@pytest.fixture(autouse=True)
def _setup(fake_db: FakeSupabase):
    platform_flags.reset_cache()
    fake_db.add("subscriptions", id="s", restaurant_id="rest-A", plan_tier="pro", status="active")
    yield
    platform_flags.reset_cache()


def _add(client, kind: str) -> dict:
    res = client.post("/api/owner/alpha/printers", json={"kind": kind, "name": "Kitchen"}, headers=auth(OWNER_A))
    assert res.status_code == 201, res.text
    return res.json()


def test_ticket_is_a_bitmap_of_the_paper_width() -> None:
    for locale in ("he", "en"):
        image = render_ticket(ORDER, width=576, locale=locale, timezone="Asia/Jerusalem")
        assert image.mode == "1" and image.width == 576 and image.height > 200
        assert image.histogram()[0] > 500  # something was drawn
    data = base64.b64decode(raster(Image.new("1", (16, 1), 1)))
    assert data == b"\x00\x00"  # white paper: no dots


def test_star_printer_polls_fetches_and_confirms(client, fake_db: FakeSupabase) -> None:
    added = _add(client, "star")
    path = added["path"]
    assert added["path"].split("/")[-1] not in str(fake_db.tables["print_targets"])  # only its hash is kept
    assert client.post(path, json={}).json() == {"jobReady": False}

    assert client.post(f"/api/owner/alpha/printers/{'0' * 32}/test", headers=auth(OWNER_A)).status_code == 404
    target = fake_db.tables["print_targets"][0]
    target["id"] = "00000000-0000-0000-0000-000000000009"
    assert client.post(f"/api/owner/alpha/printers/{target['id']}/test", headers=auth(OWNER_A)).status_code == 202
    poll = client.post(path, json={}).json()
    assert poll["jobReady"] is True
    png = client.get(path, params={"type": "image/png", "token": poll["jobToken"]})
    assert png.status_code == 200 and Image.open(io.BytesIO(png.content)).width == 576
    assert client.post(path, json={}).json() == {"jobReady": False}  # handed out, not repeated at once
    assert client.delete(path, params={"code": "200 OK", "token": poll["jobToken"]}).status_code == 200
    assert fake_db.tables["print_jobs"][0]["status"] == "done"


def test_epson_printer_gets_xml_and_reports_back(client, fake_db: FakeSupabase) -> None:
    path = _add(client, "epson")["path"]
    idle = client.post(path, data={"ConnectionType": "GetRequest", "ID": ""})
    assert idle.status_code == 200 and idle.content == b""
    fake_db.add("print_jobs", id="job-1", restaurant_id="rest-A", target_id=fake_db.tables["print_targets"][0]["id"],
                order_id=None, status="queued", attempts=0,
                created_at="2999-01-01T00:00:00+00:00", updated_at="2999-01-01T00:00:00+00:00")
    job = client.post(path, data={"ConnectionType": "GetRequest", "ID": ""})
    assert "<PrintRequestInfo" in job.text and '<image width="576"' in job.text
    done = client.post(path, data={"ConnectionType": "SetResponse", "ResponseFile": '<response success="true"/>'})
    assert done.status_code == 200 and fake_db.tables["print_jobs"][0]["status"] == "done"


def test_printers_are_private(client) -> None:
    path = _add(client, "star")["path"]
    assert client.get("/api/owner/alpha/printers", headers=auth(OWNER_B)).status_code == 403
    assert client.post("/api/print/star/wrong-token", json={}).status_code == 404
    assert client.post(path.replace("/star/", "/epson/"), data={}).status_code == 404
    listed = client.get("/api/owner/alpha/printers", headers=auth(OWNER_A)).json()
    assert {k["kind"] for k in listed["kinds"]} == {"star", "epson"}


def test_ticket_says_where_marks_removals_boxes_notes_and_counts_items() -> None:
    order = {
        **ORDER, "table_number": None, "source": "named", "guest_label": "דנה",
        "lines": [{"quantity": 2, "name_snapshot": "חומוס", "variant_name": None,
                   "modifier_snapshot": [{"name": "ללא בצל"}, {"name": "טחינה"}], "notes": "אלרגיה"}],
    }
    rows = ticket_rows(order, locale="he", timezone="Asia/Jerusalem")
    texts = [row.text for row in rows]
    assert texts[:2] == ["לאיסוף", "דנה"]
    assert "- ללא בצל" in texts and "+ טחינה" in texts
    assert [row.text for row in rows if row.boxed][0] == "אלרגיה"
    assert texts[-1] == "סה״כ פריטים: 2"
