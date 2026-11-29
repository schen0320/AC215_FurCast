"""Route each prediction to its independently deployed backend."""

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from app import AdoptionRequest
from prediction_schema import PredictionInput

from .http import configure_http, read_photo
from .schemas import PREDICTIONS

SERVICES = ("breed", "pawpularity", "adoption-speed", "austin")
BREED_PAGE = Path(__file__).resolve().parents[2] / "frontend-app/breed-identification.html"
RELOCATED_BREED_PAGE = BREED_PAGE.parent / "previous_demo_html" / BREED_PAGE.name
CLIENT_ERRORS = {
    400: "Invalid prediction input",
    413: "Request exceeds model size limits",
    415: "Unsupported input type",
    422: "Invalid prediction input",
    429: "Model is busy",
    503: "Model inference unavailable",
    504: "Model inference timed out",
}


def backend_urls():
    urls = {}
    for service in SERVICES:
        key = service.upper().replace("-", "_") + "_BACKEND_URL"
        url = os.environ.get(key, "").rstrip("/")
        parts = urlsplit(url)
        if (parts.scheme not in {"http", "https"} or not parts.hostname
                or parts.username or parts.password or parts.path or parts.query or parts.fragment):
            raise ValueError(f"{key} must be an HTTP(S) origin")
        urls[service] = url
    return urls


def create_app(urls=None, deadline=None):
    @asynccontextmanager
    async def lifespan(api):
        api.state.urls = backend_urls() if urls is None else urls
        api.state.deadline = float(os.getenv("GATEWAY_DEADLINE_SECONDS", "125")) if deadline is None else deadline
        if not 0 < api.state.deadline <= 600:
            raise ValueError("Gateway deadline must be between 0 and 600 seconds")
        async with httpx.AsyncClient(
            trust_env=False, timeout=httpx.Timeout(api.state.deadline, connect=2, pool=1),
            limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
        ) as client:
            api.state.client = client
            yield

    api = FastAPI(title="FurCast Gateway", lifespan=lifespan)
    configure_http(api, "gateway",
                   image_routes=["/api/predict/breed", "/api/predict/pawpularity", "/predict-breed"],
                   json_routes=["/api/predict/adoption-speed", "/api/predict/austin"])

    async def forward(model, request, **kwargs):
        try:
            async with asyncio.timeout(api.state.deadline):
                response = await api.state.client.post(
                    api.state.urls[model] + "/predict",
                    headers={"X-Request-ID": request.state.request_id},
                    **kwargs,
                )
        except httpx.PoolTimeout as exc:
            raise HTTPException(503, "Gateway is busy") from exc
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise HTTPException(504, "Model request timed out") from exc
        except httpx.NetworkError as exc:
            raise HTTPException(503, "Model service unavailable") from exc
        except httpx.HTTPError as exc:
            raise HTTPException(502, "Invalid model service response") from exc
        if response.status_code in CLIENT_ERRORS:
            raise HTTPException(response.status_code, CLIENT_ERRORS[response.status_code])
        if response.status_code != 200:
            raise HTTPException(502, "Model service failed")
        try:
            payload = response.json()
            prediction = PREDICTIONS[model].model_validate(payload)
            return JSONResponse(prediction.model_dump(mode="json"))
        except (ValueError, RecursionError) as exc:
            raise HTTPException(502, "Invalid model service response") from exc

    @api.get("/api/health")
    def health():
        return {"status": "ok"}

    @api.get("/api/ready")
    async def ready():
        async def check(model, url):
            try:
                async with asyncio.timeout(2):
                    response = await api.state.client.get(url + "/ready")
                return model, response.status_code == 200
            except (TimeoutError, httpx.HTTPError):
                return model, False

        results = dict(await asyncio.gather(*(check(*item) for item in api.state.urls.items())))
        healthy = all(results.values())
        return JSONResponse({"status": "ready" if healthy else "degraded", "models": results},
                            200 if healthy else 503)

    @api.get("/", include_in_schema=False)
    def demo():
        return FileResponse(RELOCATED_BREED_PAGE if RELOCATED_BREED_PAGE.is_file() else BREED_PAGE)

    async def photo(model, request, file):
        data = await read_photo(file)
        return await forward(model, request, files={"file": ("photo", data, file.content_type)})

    @api.post("/predict-breed", include_in_schema=False)
    @api.post("/api/predict/breed", response_model=PREDICTIONS["breed"])
    async def breed(request: Request, file: UploadFile = File(...)):
        return await photo("breed", request, file)

    @api.post("/api/predict/pawpularity", response_model=PREDICTIONS["pawpularity"])
    async def pawpularity(request: Request, file: UploadFile = File(...)):
        return await photo("pawpularity", request, file)

    @api.post("/api/predict/adoption-speed", response_model=PREDICTIONS["adoption-speed"])
    async def adoption(request: Request, body: AdoptionRequest):
        return await forward("adoption-speed", request, json=body.model_dump())

    @api.post("/api/predict/austin", response_model=PREDICTIONS["austin"])
    async def austin(request: Request, body: PredictionInput):
        return await forward("austin", request, json=body.model_dump())

    return api


app = create_app()
