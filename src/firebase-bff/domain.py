"""Map distributed model responses to the existing React contract."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

STATUSES = ("ok", "not_available", "outside_model_window", "no_photo", "model_error")
MODEL = {
    "adoption30d": ("Austin LightGBM", "austin_animal_center"),
    "remainingStay": ("Austin Cox", "austin_animal_center"),
    "photoScore": ("Pawpularity", "petfinder_my"),
    "breed": ("Breed Identification", "oxford_iiit_pet"),
}


def now():
    return datetime.now(timezone.utc).isoformat()


def today():
    return datetime.now(ZoneInfo("America/Chicago")).date()


def seconds_until(hour, minute, current=None):
    """Seconds until the next hour:minute in shelter local time (America/Chicago, DST-aware)."""
    current = current or datetime.now(ZoneInfo("America/Chicago"))
    target = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= current:
        target = (target + timedelta(days=1)).replace(hour=hour, minute=minute)
    return (target - current).total_seconds()


def provenance(key, version=None):
    model, population = MODEL[key]
    return {"source": "model", "model": model, "population": population,
            "modelVersion": version, "computedAt": now()}


def photo_score(photo_id, result=None):
    status = "ok" if result else "model_error" if photo_id else "no_photo"
    return {
        "status": status, "reason": None if result else status, "photoId": photo_id,
        "rawScore": result["pawpularity_prediction_raw"] if result else None,
        "displayScore": result["display_score_1_100"] if result else None,
        "meaning": result["meaning"] if result else None, "sourceInfo": provenance("photoScore"),
    }


def camel_keys(value):
    if isinstance(value, list):
        return [camel_keys(item) for item in value]
    if not isinstance(value, dict):
        return value
    return {
        key.split("_")[0] + "".join(part.title() for part in key.split("_")[1:]): camel_keys(item)
        for key, item in value.items()
    }


def breed_score(photo_id, result=None):
    status = "ok" if result else "model_error" if photo_id else "no_photo"
    return {
        "status": status, "reason": None if result else status, "photoId": photo_id,
        "predictions": result["predictions"] if result else None,
        "assessment": camel_keys(result["assessment"]) if result else None,
        "datasetVersion": result["dataset_version"] if result else None,
        "sourceInfo": provenance("breed", result.get("model_version") if result else None),
    }


def austin_input(animal):
    values = animal["predictionInput"]
    return {
        "episode_id": animal["episodeId"], "species": values["species"],
        "intake_type": values["intakeType"], "intake_condition": values["intakeCondition"],
        "sex_at_intake": values["sexAtIntake"], "breed_at_intake": values["breedAtIntake"],
        "color_at_intake": values["colorAtIntake"], "age_days_approx": values["ageDaysApprox"],
        "intake_month": animal["intakeMonth"], "days_in_shelter": animal["daysInShelter"],
    }


def austin_outputs(days, result, status):
    base = {"status": status, "reason": None if result else status, "daysInShelter": days}
    adoption = {
        **base, "pAdoptNext30": result["p_adopt_next30"] if result else None,
        "horizonDays": result["horizon_days"] if result else None, "sourceInfo": provenance("adoption30d"),
    }
    remaining = {
        **base, "statistic": "median", "endpoint": "any_exit", "estimatedDays": None,
        "exceedsPredictionWindow": None, "lowerBoundDays": None, "sourceInfo": provenance("remainingStay"),
    }
    if result:
        remaining.update(camel_keys(result["remaining_stay"]))
    return adoption, remaining


def shelter_days(intake, exit_date=None):
    end = date.fromisoformat(exit_date) if exit_date else today()
    return (end - date.fromisoformat(intake)).days


def unavailable_if_stale(animal):
    days = shelter_days(animal["intakeDate"], animal["exitDate"])
    animal["daysInShelter"] = days
    if animal["ageGroupSource"] != "staff":
        approximate = animal["predictionInput"]["ageDaysApprox"]
        if approximate is None:
            animal["ageGroup"], animal["ageGroupSource"] = None, None
        else:
            age = approximate + days
            baby = "Kitten" if animal["species"] == "Cat" else "Puppy"
            group = "Senior" if age >= 2555 else "Adult" if age >= 365 else "Young" if age >= 180 else baby
            animal["ageGroup"], animal["ageGroupSource"] = group, "rule"
    predictions = animal["predictions"]
    if predictions["daysInShelter"] != days:
        status = "outside_model_window" if days > 60 and not animal["exitDate"] else "not_available"
        predictions["adoption30d"], predictions["remainingStay"] = austin_outputs(days, None, status)
    return animal
