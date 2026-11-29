"""One FastAPI application per model process."""

import asyncio
import os
from contextlib import asynccontextmanager
from time import perf_counter

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from app import AdoptionRequest, decode_image
from prediction_schema import PredictionInput

from .http import configure_http, event, read_photo
from .schemas import PREDICTIONS

IMAGE_SERVICES = {"breed", "pawpularity"}


class InvalidRow(ValueError):
    pass


def create_app(model, load_predictor):
    @asynccontextmanager
    async def lifespan(api):
        async def load():
            started = perf_counter()
            try:
                api.state.predict = await run_in_threadpool(load_predictor)
            except Exception as exc:
                event("model_load_failed", service=model, error_type=type(exc).__name__,
                      duration_ms=round((perf_counter() - started) * 1000, 2))
            else:
                event("model_loaded", service=model, duration_ms=round((perf_counter() - started) * 1000, 2))

        api.state.predict = None
        task = asyncio.create_task(load())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    api = FastAPI(title=f"FurCast {model}", lifespan=lifespan)
    configure_http(api, model, image_routes=["/predict"] if model in IMAGE_SERVICES else [],
                   json_routes=[] if model in IMAGE_SERVICES else ["/predict"])
    response_model = PREDICTIONS[model]
    slot = asyncio.Lock()

    @api.get("/health")
    def health():
        return {"status": "ok"}

    @api.get("/ready")
    def ready():
        loaded = api.state.predict is not None
        return JSONResponse({"status": "ready" if loaded else "unavailable"}, 200 if loaded else 503)

    async def predict(request, value):
        predictor = api.state.predict
        if predictor is None:
            raise HTTPException(503, "Model inference unavailable")
        if slot.locked():
            raise HTTPException(429, "Model is busy")
        started = perf_counter()

        def run():
            if model in IMAGE_SERVICES:
                decode_image(value)
            output = predictor(value)
            prediction = response_model.model_validate(output)
            return JSONResponse(prediction.model_dump(mode="json"))

        async with slot:
            try:
                return await run_in_threadpool(run)
            except HTTPException:
                raise
            except InvalidRow as exc:
                raise HTTPException(400, "Prepared row is out of range") from exc
            except Exception as exc:
                event("prediction_failed", service=model, request_id=request.state.request_id,
                      error_type=type(exc).__name__)
                raise HTTPException(500, "Prediction failed") from exc
            finally:
                event("model_inference", service=model, request_id=request.state.request_id,
                      duration_ms=round((perf_counter() - started) * 1000, 2))

    if model in IMAGE_SERVICES:
        @api.post("/predict", response_model=response_model)
        async def photo(request: Request, file: UploadFile = File(...)):
            return await predict(request, await read_photo(file))
    elif model == "adoption-speed":
        @api.post("/predict", response_model=response_model)
        async def adoption(request: Request, body: AdoptionRequest):
            return await predict(request, body)
    elif model == "austin":
        @api.post("/predict", response_model=response_model)
        async def austin(request: Request, body: PredictionInput):
            return await predict(request, body)
    else:
        raise ValueError(f"Unknown model service: {model}")
    return api


def create_from_env():
    from .predictors import loader_for

    model = os.environ["FURCAST_MODEL"]
    return create_app(model, loader_for(model))
