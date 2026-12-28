"""Star CloudPRNT: POST polls, GET fetches the job, DELETE confirms it."""

from __future__ import annotations

import io

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from services.printing.base import PrintQueue, register

_MEDIA = "image/png"


class StarCloudPRNT:
    kind = "star"
    label = "Star (CloudPRNT)"

    async def handle(self, request: Request, queue: PrintQueue) -> Response:
        if request.method == "POST":
            job = await queue.next_job()
            if job is None:
                return JSONResponse({"jobReady": False})
            return JSONResponse({"jobReady": True, "mediaTypes": [_MEDIA], "jobToken": job["id"]})

        token = request.query_params.get("token", "")
        job = await queue.get_job(token) if token else await queue.next_job()
        if request.method == "GET":
            if job is None:
                return Response(status_code=404)
            out = io.BytesIO()
            (await queue.render(job)).save(out, format="PNG")
            await queue.mark_sent(job)
            return Response(out.getvalue(), media_type=_MEDIA)

        # DELETE: a code starting with "2" (or "OK") means it was printed.
        code = request.query_params.get("code", "")
        if job is not None:
            await queue.finish(job["id"], code.startswith("2") or code.upper().startswith("OK"))
        return Response(status_code=200)


register(StarCloudPRNT())
