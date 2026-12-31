"""Size limits on request bodies, uploads and PDF rendering."""

from __future__ import annotations

import io

import pypdfium2 as pdfium
from fastapi import FastAPI, File, UploadFile
from fastapi.testclient import TestClient
from PIL import Image

from core.body_limit import MAX_BODY_BYTES, MAX_MULTIPART_BYTES, BodyLimitMiddleware
from services.pdf_service import MAX_PAGE_DIMENSION_PX, pdf_to_jpeg_pages


def _app() -> TestClient:
    app = FastAPI()
    app.add_middleware(BodyLimitMiddleware)

    @app.post("/json")
    async def as_json(body: dict) -> dict:
        return {"keys": len(body)}

    @app.post("/file")
    async def as_file(file: UploadFile = File(...)) -> dict:
        return {"size": len(await file.read())}

    return TestClient(app)


def test_normal_requests_pass_through() -> None:
    client = _app()
    assert client.post("/json", json={"a": 1}).json() == {"keys": 1}
    ten_mb = b"x" * (10 * 1024 * 1024)
    assert client.post("/file", files={"file": ("a.jpg", ten_mb, "image/jpeg")}).json() == {"size": len(ten_mb)}


def test_oversized_bodies_are_refused() -> None:
    client = _app()
    big_json = b'{"a":"' + b"x" * MAX_BODY_BYTES + b'"}'
    r = client.post("/json", content=big_json, headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["detail"]["code"] == "request_too_large"
    r = client.post("/file", files={"file": ("a.jpg", b"x" * MAX_MULTIPART_BYTES, "image/jpeg")})
    assert r.status_code == 413


def test_a_chunked_body_without_a_length_is_counted() -> None:
    def chunks():
        yield b'{"a":"'
        for _ in range(6):
            yield b"x" * (1024 * 1024)
        yield b'"}'

    r = _app().post("/json", content=chunks(), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_a_huge_pdf_page_is_scaled_down() -> None:
    pdf = pdfium.PdfDocument.new()
    pdf.new_page(14400, 14400)  # 200 inches square, the PDF maximum
    pdf.new_page(595, 842)  # A4
    buf = io.BytesIO()
    pdf.save(buf)
    pdf.close()
    huge, a4 = pdf_to_jpeg_pages(buf.getvalue(), max_pages=7)
    assert max(Image.open(io.BytesIO(huge)).size) <= MAX_PAGE_DIMENSION_PX
    # A normal page renders as before, at three times its size in points.
    assert Image.open(io.BytesIO(a4)).size == (1785, 2526)
