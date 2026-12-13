"""Validate data that will be saved as shelter records."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Species = Literal["Dog", "Cat"]
AgeGroup = Literal["Puppy", "Kitten", "Young", "Adult", "Senior"]
Flag = Literal["yes", "no", "unknown"]
DocId = str


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Profile(Body):
    spayedNeutered: bool | None = None
    vaccination: Literal["fully", "partial", "none", "unknown"] = "unknown"
    goodWithKids: Flag = "unknown"
    goodWithDogs: Flag = "unknown"
    goodWithCats: Flag = "unknown"
    specialNeeds: str = Field("", max_length=2000)
    behaviorNotes: str = Field("", max_length=2000)


class PublishProfile(Profile):
    name: str = Field(min_length=1, max_length=120)


class DraftProfile(Profile):
    name: str = Field("", max_length=120)
    sexAtIntake: Literal["", "Male", "Female", "Unknown"] = ""
    intakeDate: str = Field("", max_length=10)
    intakeType: str = Field("", max_length=120)
    intakeCondition: str = Field("", max_length=120)


class DraftAttributes(Body):
    species: Species | None
    speciesSource: Literal["rule", "staff"]
    breedAtIntake: str = Field(max_length=160)
    breedSource: Literal["rule", "staff"] | None
    isMixed: bool
    ageValue: str = Field(max_length=32)
    ageUnit: Literal["years", "months", "days"]
    ageGroup: AgeGroup | Literal[""]
    ageGroupSource: Literal["rule", "staff"] | None
    colorAtIntake: str = Field(max_length=160)


class DraftFields(Body):
    profile: DraftProfile
    attributes: DraftAttributes | None = None
    description: str = Field("", max_length=5000)
    templateDescription: str | None = Field(None, max_length=5000)
    generatedDescriptionSource: Literal["template", "llm"] | None = None
    descriptionProof: str | None = Field(None, max_length=128)
    completedStep: int = Field(0, ge=0, le=4)
    coverPhotoId: str | None = Field(None, pattern=r"^[a-f0-9]{32}$")


class PartialInput(Body):
    species: Species | None = None
    intakeType: str | None = Field(None, max_length=120)
    intakeCondition: str | None = Field(None, max_length=120)
    sexAtIntake: Literal["Male", "Female", "Unknown"] | None = None
    breedAtIntake: str | None = Field(None, max_length=160)
    colorAtIntake: str | None = Field(None, max_length=160)
    ageDaysApprox: float | None = Field(None, ge=0, le=36500)


class PredictionInput(PartialInput):
    species: Species


class IntakeFinal(Body):
    coverPhotoId: DocId | None = None
    intakeDate: date
    predictionInput: PredictionInput
    isMixed: bool
    ageGroup: AgeGroup | None = None
    profile: PublishProfile
    description: str = Field(max_length=4000)
    descriptionSource: Literal["template", "staff", "llm"]
    descriptionProof: str | None = Field(None, max_length=128)


class IntakeAI(Body):
    suggestedCoverId: DocId | None = None
    breedModelPhotoId: DocId | None = None
    speciesFromBreed: Species | None = None
    austinBreedSuggestion: str | None = Field(None, max_length=160)
    austinBreedPrefilled: bool = False
    isUncertain: bool | None = None


class Edit(Body):
    field: Literal["coverPhoto", "species", "breed", "isMixed"]
    model: Literal["photo_score", "breed_identification"]
    aiValue: str | None = Field(None, max_length=160)
    finalValue: str | None = Field(None, max_length=160)


class Publish(Body):
    draftVersion: int | None = Field(default=None, ge=0)
    intakeId: DocId
    submittedAt: datetime
    ai: IntakeAI
    final: IntakeFinal
    edits: list[Edit] = Field(max_length=4)


class Text(Body):
    text: str = Field(max_length=4000)
    source: Literal["template", "staff", "llm"] = "staff"
    descriptionProof: str | None = Field(None, max_length=128)


class BioProfile(Profile):
    """Staff-entered profile facts the description draft may use (sent to Gemini when enabled)."""
    name: str = Field(min_length=1, max_length=120)
    sexAtIntake: Literal["", "Unknown", "Male", "Female"] = ""


class BioAttributes(Body):
    species: Species | None = None
    breedAtIntake: str = Field("", max_length=160)
    isMixed: bool = False
    colorAtIntake: str = Field("", max_length=160)


class DescriptionDraft(Body):
    profile: BioProfile
    attributes: BioAttributes | None = None
    ageGroup: AgeGroup | None = None


# Outcomes follow the Austin Animal Center outcome types the models were trained on
ExitReason = Literal["adopted", "transferred", "returned_to_owner", "died", "euthanized", "other"]
HoldReason = Literal["medical", "behavior", "stray_hold", "foster", "other"]


class Hold(Body):
    reason: HoldReason
    note: str | None = Field(None, max_length=600)


class Update(Body):
    revision: int | None = Field(default=None, ge=0)
    name: str | None = Field(None, min_length=1, max_length=120)
    coverPhotoId: DocId | None = None
    status: Literal["exited", "in_care"] | None = None  # "in_care" reverts a recorded exit
    exitDate: date | None = None
    exitReason: ExitReason | None = None
    hold: Hold | None = None  # null releases a hold
    intakeDate: date | None = None
    predictionInput: PartialInput | None = None
    isMixed: bool | None = None
    ageGroup: AgeGroup | None = None
    profile: Profile | None = None
    description: Text | None = None


class Shelter(Body):
    name: str = Field(min_length=1, max_length=120)
    address: str | None = Field(None, max_length=400)
    phone: str | None = Field(None, max_length=80)
    email: str | None = Field(None, max_length=160)
    openingHours: str | None = Field(None, max_length=400)
    website: str | None = Field(None, max_length=400)
    description: str | None = Field(None, max_length=2000)


class PhotoSelection(Body):
    coverPhotoId: DocId


class RatePhotos(Body):
    photoIds: list[DocId] | None = Field(None, max_length=5)


class Suggestion(Body):
    message: str = Field(min_length=1, max_length=600)
    actionLabel: str | None = Field(None, max_length=120)


class ResolveSuggestion(Body):
    status: Literal["open", "done", "dismissed"]
    expectedStatus: Literal["open", "done", "dismissed"] | None = None
