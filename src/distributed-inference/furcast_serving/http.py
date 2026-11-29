"""HTTP limits and request logging shared by the gateway and model services."""

import json
import logging
import re
from time import perf_counter
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse

from app import MAX_BYTES

LOG = logging.getLogger("furcast.serving")
LOG.addHandler(logging.StreamHandler())
LOG.setLevel(logging.INFO)
LOG.propagate = False
IMAGE_TYPES = {"image/jpeg", "image/png"}
JSON_LIMIT = 64 * 1024
MULTIPART_LIMIT = MAX_BYTES + 64 * 1024


def event(name, **fields):
    LOG.info(json.dumps({"event": name, **fields}, separators=(",", ":")))


class RequestMiddleware:
    def __init__(self, app, service, image_routes, json_routes):
        self.app = app
        self.service = service
        self.image_routes = image_routes
        self.json_routes = json_routes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        started = perf_counter()
        request_id = uuid4().hex
        headers = dict(scope["headers"])
        inherited = headers.get(b"x-request-id", b"")
        if self.service != "gateway" and re.fullmatch(rb"[a-f0-9]{32}", inherited):
            request_id = inherited.decode("ascii")
        scope["state"] = {**scope.get("state", {}), "request_id": request_id}
        status = 500

        async def respond(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"].append((b"x-request-id", request_id.encode()))
            await send(message)

        try:
            path = scope["path"].rstrip("/")
            if scope["method"] == "POST" and (path in self.image_routes or path in self.json_routes):
                image_route = path in self.image_routes
                limit = MULTIPART_LIMIT if image_route else JSON_LIMIT
                size = headers.get(b"content-length")
                if size is not None and size.isdigit() and int(size) > limit:
                    return await JSONResponse({"detail": "Request body too large"}, 413)(scope, receive, respond)
                media = headers.get(b"content-type", b"").split(b";", 1)[0].strip().lower()
                if not image_route and media != b"application/json":
                    return await JSONResponse({"detail": "Expected application/json"}, 415)(scope, receive, respond)
                body = bytearray()
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > limit:
                        return await JSONResponse({"detail": "Request body too large"}, 413)(scope, receive, respond)
                    body.extend(chunk)
                    if not message.get("more_body", False):
                        break
                pending = bytes(body)
                del body
                original_receive = receive

                async def replay():
                    nonlocal pending
                    if pending is None:
                        return await original_receive()
                    data, pending = pending, None
                    return {"type": "http.request", "body": data, "more_body": False}

                receive = replay
            return await self.app(scope, receive, respond)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            event("http_request", service=self.service, route=route, status=status,
                  request_id=request_id, duration_ms=round((perf_counter() - started) * 1000, 2))


async def validation_error(_request, exc):
    fields = [".".join(map(str, error["loc"])) for error in exc.errors()]
    return JSONResponse({"detail": "Invalid prediction input", "fields": fields}, 422)


def configure_http(api, service, image_routes=(), json_routes=()):
    api.add_middleware(RequestMiddleware, service=service, image_routes=set(image_routes), json_routes=set(json_routes))
    api.add_exception_handler(RequestValidationError, validation_error)


async def read_photo(file: UploadFile) -> bytes:
    if file.content_type not in IMAGE_TYPES:
        raise HTTPException(415, "Upload a JPEG or PNG image")
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Image exceeds 8 MB")
    return data
