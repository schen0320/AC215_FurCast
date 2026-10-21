"""Minimal image-upload API for the breed classifier."""

from __future__ import annotations

import io
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from PIL import Image, UnidentifiedImageError

from breed_identification import REPOSITORY_ROOT
from .predict import BreedPredictor

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
DEFAULT_CHECKPOINT = REPOSITORY_ROOT / "results" / "breed_identification" / "experiments" / "product_v1" / "best_model.pth"


@asynccontextmanager
async def lifespan(app: FastAPI):
    checkpoint = Path(os.environ.get("BREED_MODEL_PATH", str(DEFAULT_CHECKPOINT)))
    app.state.predictor = BreedPredictor(checkpoint)
    yield
    del app.state.predictor


app = FastAPI(title="FurCast Breed Identification", lifespan=lifespan)


@app.get("/", include_in_schema=False)
def demo():
    return FileResponse(REPOSITORY_ROOT / "src" / "frontend-app" / "breed-identification.html")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "model_version": app.state.predictor.model_version,
            "model_sha256": app.state.predictor.model_sha256}


@app.post("/predict-breed")
async def predict_breed(file: UploadFile = File(...)) -> dict:
    if file.content_type not in {"image/jpeg", "image/png"}:
        raise HTTPException(status_code=415, detail="Upload a JPEG or PNG image")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds 8 MB")
    return await run_in_threadpool(decode_and_predict, data)


def decode_and_predict(data: bytes) -> dict:
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in {"JPEG", "PNG"}:
                raise HTTPException(status_code=415, detail="Upload a JPEG or PNG image")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise HTTPException(status_code=413, detail="Image dimensions are too large")
            image.load()
            return app.state.predictor.predict_image(image, top_k=3)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(status_code=400, detail="Invalid or unreadable image") from exc
