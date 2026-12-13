"""Local HTTP adapters for Adoption Speed, Pawpularity, and Breed."""
import io
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from backends import CLIBackends, InferenceTimeout, InferenceUnavailable

MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 20_000_000
LOG = logging.getLogger('furcast.modules')


class AdoptionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    split: Literal['train', 'validation'] = 'validation'
    row: int = Field(ge=0, strict=True)


def decode_image(data):
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in ('JPEG', 'PNG'):
                raise HTTPException(415, 'Upload a JPEG or PNG image')
            if image.width * image.height > MAX_PIXELS:
                raise HTTPException(413, 'Image dimensions are too large')
            image.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(400, 'Invalid or unreadable image') from exc


def invoke(function, *args):
    try:
        return function(*args)
    except InferenceTimeout as exc:
        raise HTTPException(504, 'Inference timed out') from exc
    except InferenceUnavailable as exc:
        LOG.error('Model environment, artifacts, or inference unavailable')
        raise HTTPException(503, 'Model inference unavailable') from exc


def create_app(backends=None):
    backend = backends if backends is not None else CLIBackends()
    api = FastAPI(title='FurCast Module APIs')

    @api.get('/health')
    def health():
        # Liveness only: models are loaded by isolated workers per request.
        return {'status': 'ok', 'check': 'liveness'}

    @api.post('/predict/adoption-speed')
    def adoption(request: AdoptionRequest):
        return invoke(backend.adoption, request.split, request.row)

    async def image_prediction(file, predict):
        if file.content_type not in ('image/jpeg', 'image/png'):
            raise HTTPException(415, 'Upload a JPEG or PNG image')
        data = await file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, 'Image exceeds 8 MB')

        def run():
            decode_image(data)
            with TemporaryDirectory(prefix='furcast-photo-') as directory:
                path = Path(directory) / 'input.image'
                path.write_bytes(data)
                return invoke(predict, path)
        return await run_in_threadpool(run)

    @api.post('/predict/pawpularity')
    async def pawpularity(file: UploadFile = File(...)):
        return await image_prediction(file, backend.pawpularity)

    @api.post('/predict/breed')
    async def breed(file: UploadFile = File(...)):
        return await image_prediction(file, backend.breed)

    return api


app = create_app()
