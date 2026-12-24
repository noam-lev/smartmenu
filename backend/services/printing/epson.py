"""Epson Server Direct Print: the printer POSTs, we answer with ePOS-Print XML."""

from __future__ import annotations

import base64
import re

from fastapi import Request, Response
from PIL import Image, ImageOps

from services.printing.base import PrintQueue, register

_XML = "text/xml; charset=utf-8"
_NS = "http://www.epson-pos.com/schemas/2011/03/epos-print"


def raster(image: Image.Image) -> str:
    """ePOS mono raster: one bit per dot, set = black, rows padded to whole bytes."""
    inverted = ImageOps.invert(image.convert("L")).convert("1", dither=Image.Dither.NONE)
    return base64.b64encode(inverted.tobytes()).decode()


def print_request(job_id: str, image: Image.Image) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<PrintRequestInfo Version="2.00"><ePOSPrint>'
        "<Parameter><devid>local_printer</devid><timeout>10000</timeout>"
        f"<printjobid>{job_id.replace('-', '')[:30]}</printjobid></Parameter>"
        f'<PrintData><epos-print xmlns="{_NS}">'
        f'<image width="{image.width}" height="{image.height}" color="color_1" mode="mono">'
        f"{raster(image)}</image>"
        '<feed line="2"/><cut type="feed"/>'
        "</epos-print></PrintData></ePOSPrint></PrintRequestInfo>"
    )


class EpsonServerDirectPrint:
    kind = "epson"
    label = "Epson (Server Direct Print)"

    async def handle(self, request: Request, queue: PrintQueue) -> Response:
        if request.method != "POST":
            return Response(status_code=405)
        form = await request.form()
        if form.get("ConnectionType") == "SetResponse":
            # Matched with patterns: the answer is tiny and no XML parser touches printer input.
            result = str(form.get("ResponseFile") or "")[:20000]
            job = await queue.oldest_sent()
            if job is not None and "success=" in result:
                await queue.finish(job["id"], re.search(r'success="(true|1)"', result) is not None)
            return Response(status_code=200)

        job = await queue.next_job()
        if job is None:
            return Response(status_code=200, media_type=_XML)  # empty body: nothing to print
        body = print_request(job["id"], await queue.render(job))
        await queue.mark_sent(job)
        return Response(body, media_type=_XML)


register(EpsonServerDirectPrint())
