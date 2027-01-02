"""Replay only a bounded, verified snapshot of the saved recording."""

import re
from io import BytesIO

from fastapi import Request
from fastapi.responses import Response, StreamingResponse

from .media import first_frame


def poster(snapshot: bytes) -> Response:
    # A .webp sidecar can be changed independently, even in existing libraries.
    image = BytesIO()
    first_frame(snapshot).to_image().save(image, format="WEBP", quality=91)
    return Response(image.getvalue(), media_type="image/webp")


def replay(request: Request, snapshot: bytes, digest: str) -> Response:
    """Serve browser seeks from the verified bytes without reopening a mutable path."""
    size = len(snapshot)
    etag = f'"{digest}"'
    headers = {"Accept-Ranges": "bytes", "ETag": etag}
    status, start, end = 200, 0, size
    spec = request.headers.get("range")
    # Browsers request one interval. For multiple ranges or an obsolete validator
    # return the complete representation instead of constructing a multipart body.
    if spec and "," not in spec and request.headers.get("if-range", etag) == etag:
        match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", spec.strip(), re.IGNORECASE)
        if not match or not any(match.groups()):
            return Response(status_code=400)
        left, right = match.groups()
        if left:
            start = int(left)
            if right:
                end = min(int(right) + 1, size)
        else:
            start = max(0, size - int(right))
        if start >= end:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end - 1}/{size}"
    headers["Content-Length"] = str(end - start)

    async def chunks():
        view = memoryview(snapshot)
        chunk_size = 64 * 1024
        for offset in range(start, end, chunk_size):
            yield view[offset : min(end, offset + chunk_size)]

    return StreamingResponse(chunks(), status_code=status, headers=headers, media_type="video/mp4")
