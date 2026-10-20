"""Validated model-side inputs and public adoption/stay outputs."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PredictionInput(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)

    episode_id: str = Field(min_length=1)
    species: str | None
    intake_type: str | None
    intake_condition: str | None
    sex_at_intake: str | None
    breed_at_intake: str | None
    color_at_intake: str | None
    age_days_approx: float | None = Field(ge=0)
    intake_month: int = Field(ge=1, le=12, strict=True)
    days_in_shelter: int = Field(ge=0, le=60, strict=True)


class RemainingStay(BaseModel):
    model_config = ConfigDict(extra='forbid')

    statistic: Literal['median'] = 'median'
    endpoint: Literal['any_exit'] = 'any_exit'
    estimated_days: int | None = Field(ge=0, strict=True)
    exceeds_prediction_window: bool
    lower_bound_days: int | None = Field(ge=0, strict=True)

    @model_validator(mode='after')
    def check_window(self):
        if self.exceeds_prediction_window:
            if self.estimated_days is not None or self.lower_bound_days is None:
                raise ValueError('Beyond-window estimates require a lower bound and no exact estimate')
        elif self.estimated_days is None or self.lower_bound_days is not None:
            raise ValueError('Within-window estimates require an exact estimate and no lower bound')
        return self


class PredictionOutput(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)

    episode_id: str = Field(min_length=1)
    days_in_shelter: int = Field(ge=0, le=60, strict=True)
    horizon_days: Literal[30] = 30
    p_adopt_next30: float = Field(ge=0, le=1)
    remaining_stay: RemainingStay
