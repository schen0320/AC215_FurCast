"""Public prediction response contracts; Austin's definition is shared verbatim."""

from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat

from prediction_schema import PredictionOutput


class BreedPolicy(BaseModel):
    version: str
    min_top1_probability: float = Field(ge=0, le=1)
    min_top1_margin: float = Field(ge=0, le=1)


class BreedAssessment(BaseModel):
    status: Literal["uncertain", "candidate"]
    is_uncertain: bool
    requires_human_review: bool
    display_label: str | None
    reason_codes: list[str]
    top1_probability: float = Field(ge=0, le=1)
    top1_margin: float = Field(ge=0, le=1)
    policy: BreedPolicy


class BreedCandidate(BaseModel):
    breed: str
    probability: float = Field(ge=0, le=1)


class BreedResponse(BaseModel):
    model_name: str
    model_version: str
    model_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    dataset_version: str
    assessment: BreedAssessment
    predictions: list[BreedCandidate] = Field(min_length=3, max_length=3)


class PawpularityResponse(BaseModel):
    pawpularity_prediction_raw: FiniteFloat
    display_score_1_100: float = Field(ge=1, le=100)
    meaning: str


class AdoptionResponse(BaseModel):
    split: Literal["train", "validation"]
    matrix_row: int = Field(ge=0)
    p_slow: float = Field(ge=0, le=1)
    threshold: FiniteFloat
    predicted_slow: Literal[0, 1]


PREDICTIONS = {
    "breed": BreedResponse,
    "pawpularity": PawpularityResponse,
    "adoption-speed": AdoptionResponse,
    "austin": PredictionOutput,
}
