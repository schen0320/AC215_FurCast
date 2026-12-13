"""Staff-facing /api/v1 adapter for Firebase and the private inference gateway."""

import asyncio
import hmac
import io
import json
import logging
import os
import re
import time
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from PIL import Image
from starlette.concurrency import run_in_threadpool

import llm_text
import suggestion_rules as rules
from domain import (MODEL, STATUSES, austin_input, austin_outputs, breed_score, now, photo_score, seconds_until,
                    shelter_days, today, unavailable_if_stale)
from models import (DescriptionDraft, DraftFields, PhotoSelection, Publish, RatePhotos,
                    ResolveSuggestion, Shelter, Suggestion, Update)
from store import AUTH_FAILURES, ApiError, FirebaseStore, upstream_auth_error

API = "/api/v1"
ALLOWED = {"open": {"done", "dismissed"}, "done": {"open"}, "dismissed": set()}
MIME = {"JPEG": "image/jpeg", "PNG": "image/png"}
MAX_PHOTOS = 5
MAX_BYTES = 8 * 1024 * 1024
MAX_RECORDS = 500
LOG = logging.getLogger(__name__)
SHELTER_FIELDS = ("name", "address", "phone", "email", "openingHours", "website", "description", "updatedAt")
CATALOG = Path(__file__).with_name("model_catalog.json")


class Registration(BaseModel):
    organizationName: str = Field(min_length=1, max_length=120)


class Invitation(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class InvitationAcceptance(BaseModel):
    workspaceId: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    code: str = Field(pattern=r"^[a-f0-9]{32}$")


class SharedDraftUpdate(BaseModel):
    version: int = Field(ge=0)
    fields: DraftFields


def invalid(message):
    return ApiError(422, "VALIDATION_ERROR", message)


def field_paths(errors):
    """Dotted paths of invalid request fields, without the body/query/path/header prefix."""
    paths = []
    for error in errors:
        loc = [str(part) for part in error.get("loc", ())]
        path = ".".join(loc[1:]) or ".".join(loc)
        if path and path not in paths:
            paths.append(path)
    return paths


def doc_key(key):
    if not re.fullmatch(r"[a-f0-9]{32}", key):
        raise invalid("Invalid record ID.")
    return key


def fetch_record(store, kind, key, record=None):
    found = store.get(kind, doc_key(key)) if record is None else record
    if found is None:
        code = "INTAKE_NOT_FOUND" if kind == "intakes" else "ANIMAL_NOT_FOUND"
        raise ApiError(404, code, "Record not found.")
    return found


def load_animal(store, key):
    # Evaluate rule suggestions on load too, so records saved before the rules existed
    # expose the same (deterministic) suggestion IDs on read as on the next write.
    animal = fetch_record(store, "animals", key)
    rules.evaluate(animal, animal.get("updatedAt") or now())
    return animal


def ensure_draft(record):
    if record.get("status") == "discarded":
        raise ApiError(404, "INTAKE_NOT_FOUND", "This draft was deleted.")
    if record.get("status") != "draft":
        raise ApiError(409, "INTAKE_ALREADY_PUBLISHED", "This intake is already published.")


def photo_data(file):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ApiError(413, "PAYLOAD_TOO_LARGE", "Each photo must be 8 MiB or smaller.")
    try:
        with Image.open(io.BytesIO(data)) as image:
            mime = MIME.get(image.format)
            if mime is None or mime != file.content_type:
                raise ApiError(415, "UNSUPPORTED_MEDIA_TYPE", "Upload a valid JPEG or PNG.")
            if image.width * image.height > 20_000_000:
                raise ApiError(413, "PAYLOAD_TOO_LARGE", "Photo dimensions are too large.")
            image.load()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ApiError(422, "BAD_IMAGE", "Could not decode the photo.") from exc
    return data, mime


def photo_id(items, key):
    for item in items:
        if item["photoId"] == key:
            return item
    raise ApiError(404, "PHOTO_NOT_FOUND", "Photo not found.")


def build_app(store_factory=FirebaseStore, gateway_transport=None):
    @asynccontextmanager
    async def lifespan(api):
        api.state.store = store_factory()
        key = os.environ["FURCAST_MEDIA_SIGNING_KEY"]
        if len(key) < 32:
            raise ValueError("FURCAST_MEDIA_SIGNING_KEY must be at least 32 characters")
        api.state.media_key = key.encode()
        with httpx.Client(base_url=os.environ["FURCAST_GATEWAY_URL"], trust_env=False,
                          timeout=httpx.Timeout(85, connect=3), transport=gateway_transport) as client:
            api.state.gateway = client
            job = None
            # Daily recomputation of Austin predictions, in shelter local time; "off" disables it
            refresh_time = os.getenv("FURCAST_PREDICTION_REFRESH", "00:05")
            if refresh_time != "off":
                hour, minute = (int(part) for part in refresh_time.split(":"))
                job = asyncio.create_task(refresh_daily(hour, minute))
            try:
                yield
            finally:
                if job:
                    job.cancel()

    api = FastAPI(title="FurCast Firebase BFF", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    active_store = ContextVar("active_store", default=None)

    @api.middleware("http")
    async def privacy(request, call_next):
        result = await call_next(request)
        result.headers["Cache-Control"] = "private, no-store"
        result.headers["Referrer-Policy"] = "no-referrer"
        result.headers["X-Content-Type-Options"] = "nosniff"
        return result

    @api.exception_handler(ApiError)
    async def api_error(_request, exc):
        return JSONResponse(exc.payload, exc.status)

    @api.exception_handler(RequestValidationError)
    async def validation(_request, exc):
        error = {"code": "VALIDATION_ERROR", "message": "Invalid request."}
        if fields := field_paths(exc.errors()):
            error["fields"] = fields
        return JSONResponse({"error": error}, 422)

    def get_store():
        return active_store.get() or api.state.store

    def own_intake(key, actor):
        record = fetch_record(get_store(), "intakes", key)
        if not actor.get("workspaceId") and record["ownerUid"] != actor["uid"]:
            raise ApiError(404, "INTAKE_NOT_FOUND", "Intake draft not found.")
        return record

    def bearer(request: Request):
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token or len(token) > 8192:
            raise ApiError(401, "UNAUTHORIZED", "Sign in to continue.")
        return token

    async def staff(request: Request):
        store = api.state.store
        try:
            token = bearer(request)
            workspace = request.headers.get("X-FurCast-Workspace")
            if workspace is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", workspace):
                raise invalid("Invalid workspace.")
            actor = await run_in_threadpool(store.staff, token, workspace) if workspace else await run_in_threadpool(store.staff, token)
        except AUTH_FAILURES as exc:
            raise upstream_auth_error() from exc
        marker = active_store.set(store.scoped(actor["workspaceId"]) if actor.get("workspaceId") else store)
        try:
            yield actor
        finally:
            active_store.reset(marker)

    access = [Depends(staff)]

    def owner(actor=Depends(staff)):
        if actor.get("role") != "Owner":
            raise ApiError(403, "OWNER_REQUIRED", "Only the workspace owner can manage members.")
        return actor["workspaceId"]

    def model(route, **kwargs):
        try:
            r = api.state.gateway.post(f"/api/predict/{route}", **kwargs)
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError):
            return None

    def run_image(route, key):
        data, mime = get_store().photo(key)
        return model(route, files={"file": ("photo", data, mime)})

    def run_austin(animal):
        days = animal["daysInShelter"]
        status = "not_available"
        result = None
        if animal["status"] == "in_care":
            if days > 60:
                status = "outside_model_window"
            else:
                result = model("austin", json=austin_input(animal))
                status = "ok" if result else "model_error"
        pair = austin_outputs(days, result, status)
        animal["predictions"].update({
            "computedForDate": today().isoformat(), "daysInShelter": days,
            "adoption30d": pair[0], "remainingStay": pair[1],
        })

    def refresh_predictions():
        """Recompute Austin predictions made on an earlier day for every in-care animal.

        The write keeps the record's revision, so staff edits in progress do not conflict.
        If an edit landed after the read, that edit already recomputed the predictions.
        """
        refreshed = 0
        for store in api.state.store.scopes():
            for animal in store.list("animals", MAX_RECORDS):
                predictions = animal["predictions"]
                if (animal["status"] != "in_care" or predictions.get("computedForDate") == today().isoformat()
                        or (predictions.get("adoption30d") or {}).get("status") == "outside_model_window"):
                    continue
                try:
                    animal["daysInShelter"] = shelter_days(animal["intakeDate"])
                    run_austin(animal)
                    seen = animal["revision"]

                    def commit(current, seen=seen, animal=animal):
                        if current["revision"] != seen:
                            return current
                        return {**current, "daysInShelter": animal["daysInShelter"],
                                "predictions": animal["predictions"]}
                    store.mutate("animals", doc_key(animal["id"]), commit)
                    refreshed += 1
                except Exception:  # one bad record must not stop the job
                    LOG.exception("Prediction refresh failed for one animal")
        return refreshed

    async def refresh_daily(hour, minute):
        # Catch up once at startup, then run every day at hour:minute shelter time
        while True:
            try:
                count = await run_in_threadpool(refresh_predictions)
                LOG.info("Refreshed Austin predictions for %d animals", count)
            except Exception:
                LOG.exception("Daily prediction refresh failed")
            await asyncio.sleep(seconds_until(hour, minute))

    api.state.refresh_predictions = refresh_predictions

    def signature(key, expires):
        return hmac.digest(api.state.media_key, f"{key}:{expires}".encode(), "sha256").hex()

    def description_proof(actor, text):
        # Bind an exact, server-produced draft to its workspace. Use a distinct
        # domain from media signatures; never persist or send the signing key.
        scope = ["workspace", actor["workspaceId"]] if actor.get("workspaceId") else ["legacy-user", actor["uid"]]
        payload = json.dumps(["furcast.bio.v1", scope, text], ensure_ascii=False, separators=(",", ":")).encode()
        return hmac.digest(api.state.media_key, payload, "sha256").hex()

    def verified_draft(actor, text, proof):
        return bool(text and proof and hmac.compare_digest(description_proof(actor, text).encode(), proof.encode()))

    def public_description(actor, text, source, proof):
        if source == "llm" and not verified_draft(actor, text, proof):
            source = "staff"
        info = {"source": source, "updatedAt": now()}
        if source == "template":
            info["ruleId"] = "description_template_v1"
        return {"text": text, "sourceInfo": info}

    def url_for(key):
        expires = int(time.time()) + 600
        return f"{API}/media/{key}?expires={expires}&sig={signature(key, expires)}"

    def render(animal):
        animal.setdefault("exitReason", None)  # records saved before exits and holds existed
        animal.setdefault("hold", None)
        unavailable_if_stale(animal)
        rules.evaluate(animal, animal.get("updatedAt") or now())
        rules.public(animal)
        for item in animal["photos"]:
            item["url"] = url_for(item["photoId"])
        cover = animal["coverPhotoId"]
        animal["photoUrl"] = url_for(cover) if cover else None
        animal.pop("revision", None)
        return animal

    def all_records(kind):
        records = get_store().list(kind, MAX_RECORDS + 1)
        if len(records) > MAX_RECORDS:
            raise ApiError(503, "INTERNAL_ERROR", "This pilot exceeded its supported record count.")
        return records

    def all_animals():
        return [render(r) for r in all_records("animals")]

    @api.get(f"{API}/health")
    def health():
        return {"status": "ok", "time": now(), "version": "firebase-v1"}

    @api.get(f"{API}/auth/session")
    def session(actor=Depends(staff)):
        return {"name": actor["name"], "role": actor["role"], "workspaceId": actor.get("workspaceId", "legacy"),
                "organizationName": organization_name(actor)}

    @api.get(f"{API}/auth/workspaces")
    def workspaces(actor=Depends(staff)):
        return api.state.store.workspaces(actor["uid"], actor.get("legacy", False))

    @api.post(f"{API}/workspace/invitations", status_code=201)
    def invite(body: Invitation, workspace=Depends(owner)):
        email = body.email.strip().casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise invalid("Enter a valid email address.")
        return {"workspaceId": workspace, **api.state.store.invite(workspace, email)}

    @api.post(f"{API}/auth/accept-invitation", status_code=204)
    def accept_invitation(request: Request, body: InvitationAcceptance):
        try:
            api.state.store.accept_invite(bearer(request), body.workspaceId, body.code)
        except AUTH_FAILURES as exc:
            raise upstream_auth_error() from exc

    @api.get(f"{API}/workspace/members")
    def members(workspace=Depends(owner)):
        return api.state.store.members(workspace)

    @api.delete(f"{API}/workspace/members/{{uid}}", status_code=204)
    def remove_member(uid: str, workspace=Depends(owner)):
        if uid == workspace or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", uid):
            raise invalid("Invalid member.")
        api.state.store.remove_member(workspace, uid)

    @api.post(f"{API}/auth/register", status_code=204)
    def register(request: Request, body: Registration):
        name = " ".join(body.organizationName.split())
        if not name:
            raise invalid("Enter an organization name.")
        try:
            api.state.store.register(bearer(request), name)
        except AUTH_FAILURES as exc:
            raise upstream_auth_error() from exc

    def organization_name(actor):
        profile = get_store().get("config", "shelter") or {}
        return profile.get("name") or actor.get("organizationName")

    @api.get(f"{API}/media/{{key}}")
    def media(key: str, expires: int, sig: str):
        if (not re.fullmatch(r"[a-f0-9]{32}", key) or not re.fullmatch(r"[a-f0-9]{64}", sig)
                or not int(time.time()) <= expires <= int(time.time()) + 600
                or not hmac.compare_digest(signature(key, expires), sig)):
            raise ApiError(404, "PHOTO_NOT_FOUND", "Photo link is invalid or expired.")
        data, mime = get_store().photo(key)
        if mime not in MIME.values():
            raise ApiError(404, "PHOTO_NOT_FOUND", "Photo not found.")
        return Response(data, media_type=mime)

    @api.get(f"{API}/dashboard/summary", dependencies=access)
    def summary():
        animals = all_animals()
        week = today() - timedelta(days=7)
        computed = [p["sourceInfo"]["computedAt"] for a in animals for p in a["predictions"].values()
                    if isinstance(p, dict) and p["status"] == "ok"]
        return {"date": today().isoformat(), "availableForAdoption": sum(a["status"] == "in_care" and not a["hold"] for a in animals),
                "onHold": sum(a["status"] == "in_care" and bool(a["hold"]) for a in animals),
                "suggestionsActedThisWeek": sum(
                    date.fromisoformat(log["date"]) >= week for a in animals for log in a["actionHistory"]),
                "latestPredictionAt": max(computed, default=None),
                "models": [{"key": key, "model": data[0], "modelVersion": "configured"} for key, data in MODEL.items()]}

    @api.get(f"{API}/animals", dependencies=access)
    def animals(status: str = "in_care", search: str = "", species: str = "", ageGroup: str = "",
                predictionStatus: str = "", hasPhoto: bool | None = None,
                sort: str = "name", order: str = "asc", page: int = 1, pageSize: int = 20):
        keys = {"name": lambda x: x["name"].casefold(), "daysInShelter": lambda x: x["daysInShelter"],
                "pAdoptNext30": lambda x: x["predictions"]["adoption30d"]["pAdoptNext30"],
                "remainingStay": lambda x: x["predictions"]["remainingStay"]["estimatedDays"],
                "photoScore": lambda x: x["predictions"]["photoScore"]["displayScore"]}
        if sort not in keys or order not in {"asc", "desc"} or status not in {"all", "in_care", "exited"}:
            raise invalid("Invalid sort or status.")
        if not 1 <= page or not 1 <= pageSize <= 100:
            raise invalid("Invalid page.")
        matched = [a for a in all_animals() if
                   (status == "all" or a["status"] == status)
                   and (not search or search.casefold() in f"{a['name']} {a['breed'] or ''}".casefold())
                   and (not species or a["species"] in species.split(","))
                   and (not ageGroup or a["ageGroup"] in ageGroup.split(","))
                   and (not predictionStatus or a["predictions"]["adoption30d"]["status"] in predictionStatus.split(","))
                   and (hasPhoto is None or hasPhoto == bool(a["photoUrl"]))]
        key = keys[sort]
        numeric = [a for a in matched if key(a) is not None]
        ordered = sorted(numeric, key=lambda a: (key(a), a["id"]), reverse=order == "desc")
        ordered += [a for a in matched if key(a) is None]
        items = []
        for item in ordered[(page - 1) * pageSize:page * pageSize]:
            row = {k: item[k] for k in ("id", "name", "species", "breed", "ageGroup", "daysInShelter", "photoUrl",
                                        "status", "exitDate", "exitReason", "hold")}
            row["predictions"] = {k: item["predictions"][k] for k in ("adoption30d", "remainingStay", "photoScore")}
            items.append(row)
        return {"items": items, "total": len(matched), "page": page, "pageSize": pageSize,
                "pageCount": (len(matched) + pageSize - 1) // pageSize, "asOfDate": today().isoformat(),
                "openSuggestionCount": sum(s["status"] == "open" for a in matched for s in a["suggestions"])}

    @api.get(f"{API}/animals/{{key}}")
    def get_animal(key: str, actor=Depends(staff)):
        animal = fetch_record(get_store(), "animals", key)
        revision = animal["revision"]
        return {**render(animal), **({"revision": revision} if actor.get("workspaceId") else {})}

    @api.post(f"{API}/intakes/description-draft")
    def draft_description(body: DescriptionDraft, actor=Depends(staff)):
        # Works for an unsaved intake AND an existing animal being edited.
        # This request contains only the allowlisted staff-confirmed values.
        result = llm_text.draft_description(body.profile.model_dump(),
                                            body.attributes.model_dump() if body.attributes else None,
                                            body.ageGroup)
        if result["source"] == "llm":
            return {**result, "descriptionProof": description_proof(actor, result["description"])}
        return result

    @api.post(f"{API}/intakes", status_code=201)
    def create_intake(actor=Depends(staff)):
        key, stamp = uuid4().hex, now()
        created = {"intakeId": key, "createdAt": stamp, "status": "draft"}
        get_store().create("intakes", key, {**created, "photos": [], "revision": 0, "ownerUid": actor["uid"],
                                           "updatedAt": stamp, "updatedBy": actor["name"]})
        return created

    def shared_workspace(actor):
        if not actor.get("workspaceId"):
            raise ApiError(404, "INTAKE_NOT_FOUND", "Shared drafts require an organization workspace.")

    @api.get(f"{API}/intakes")
    def list_drafts(actor=Depends(staff)):
        shared_workspace(actor)
        records = get_store().list_drafts(MAX_RECORDS + 1)
        if len(records) > MAX_RECORDS:
            raise ApiError(503, "INTERNAL_ERROR", "This workspace has too many open drafts.")
        return [{"intakeId": record["intakeId"], "name": (record.get("fields", {}).get("profile") or {}).get("name") or "Untitled intake",
                 "updatedAt": record.get("updatedAt", record["createdAt"]), "updatedBy": record.get("updatedBy")}
                for record in sorted(records, key=lambda item: item.get("updatedAt", item["createdAt"]), reverse=True)]

    @api.get(f"{API}/intakes/{{key}}")
    def get_draft(key: str, actor=Depends(staff)):
        shared_workspace(actor)
        record = own_intake(key, actor)
        ensure_draft(record)
        return {"version": record.get("draftVersion", 0), "fields": record.get("fields", {}),
                "photos": [{**item, "url": url_for(item["photoId"])} for item in record["photos"]],
                "estimate": record.get("estimate")}

    @api.put(f"{API}/intakes/{{key}}")
    def save_draft(key: str, body: SharedDraftUpdate, actor=Depends(staff)):
        shared_workspace(actor)
        own_intake(key, actor)
        fields = body.fields.model_dump()
        if fields["generatedDescriptionSource"] == "llm":
            if not verified_draft(actor, fields.get("templateDescription"), fields.get("descriptionProof")):
                raise invalid("Generated draft provenance does not match the text.")
        else:
            fields.pop("descriptionProof", None)
            if fields["generatedDescriptionSource"] is None:
                fields.pop("generatedDescriptionSource")

        def save(record):
            ensure_draft(record)
            if record.get("draftVersion", 0) != body.version:
                raise ApiError(409, "VERSION_CONFLICT", "A teammate saved this draft. Reload before editing it again.")
            if fields["coverPhotoId"]:
                photo_id(record["photos"], fields["coverPhotoId"])
            return {**record, "fields": fields, "draftVersion": body.version + 1,
                    "revision": record["revision"] + 1, "updatedAt": now(), "updatedBy": actor["name"]}

        get_store().mutate("intakes", key, save)
        return {"version": body.version + 1}

    @api.delete(f"{API}/intakes/{{key}}", status_code=204)
    def delete_draft(key: str, background: BackgroundTasks, actor=Depends(staff)):
        """Delete a shared draft: it leaves the draft list and its photos are removed from storage.
        The record stays as a "discarded" marker, so a teammate who still has it open gets 404.
        The photos are deleted after the response is sent: one storage call each, nothing waits on them."""
        shared_workspace(actor)
        store = get_store()
        own_intake(key, actor)
        removed = []

        def discard(record):
            ensure_draft(record)
            removed[:] = [item["photoId"] for item in record["photos"]]
            return {**record, "status": "discarded", "photos": [], "estimate": None,
                    "revision": record["revision"] + 1, "updatedAt": now(), "updatedBy": actor["name"]}

        store.mutate("intakes", key, discard)

        def remove_photos(photos=tuple(removed)):
            for photo in photos:
                try:
                    store.remove_photo(photo)
                except Exception:  # an orphaned photo is harmless; never fail the request for it
                    LOG.exception("Could not remove a deleted draft's photo")
        background.add_task(remove_photos)
        return Response(status_code=204)

    @api.get(f"{API}/intakes/{{key}}/photos")
    def intake_photos(key: str, actor=Depends(staff)):
        draft = own_intake(key, actor)
        ensure_draft(draft)
        return {"photos": [{**item, "url": url_for(item["photoId"])} for item in draft["photos"]]}

    @api.post(f"{API}/intakes/{{key}}/photos", status_code=201)
    def upload(key: str, files: list[UploadFile] = File(...), actor=Depends(staff)):
        store = get_store()
        draft = own_intake(key, actor)
        ensure_draft(draft)
        if not 1 <= len(files) <= MAX_PHOTOS or len(files) + len(draft["photos"]) > MAX_PHOTOS:
            raise invalid(f"An intake may contain at most {MAX_PHOTOS} photos.")
        uploads = []
        for file in files:
            data, mime = photo_data(file)
            uploads.append(({"photoId": uuid4().hex, "fileName": Path(file.filename or "photo").name[:160],
                             "contentType": mime, "uploadedAt": now()}, data))
        added = []
        try:
            for metadata, data in uploads:
                store.add_photo(metadata["photoId"], data, metadata["contentType"])
                added.append(metadata)

            def change(draft):
                ensure_draft(draft)
                if len(draft["photos"]) + len(added) > MAX_PHOTOS:
                    raise invalid(f"An intake may contain at most {MAX_PHOTOS} photos.")
                draft["photos"].extend(added)
                draft["revision"] += 1
                draft.update(updatedAt=now(), updatedBy=actor["name"])
                return draft

            store.mutate("intakes", key, change)
        except ApiError:
            for item in added:
                store.remove_photo(item["photoId"])
            raise
        return {"photos": [{**item, "url": url_for(item["photoId"])} for item in added]}

    @api.delete(f"{API}/intakes/{{key}}/photos/{{photo}}", status_code=204)
    def delete_photo(key: str, photo: str, actor=Depends(staff)):
        store = get_store()
        own_intake(key, actor)

        def change(draft):
            ensure_draft(draft)
            item = photo_id(draft["photos"], photo)
            draft["photos"].remove(item)
            if ((draft.get("estimate") or {}).get("breedModel") or {}).get("photoId") == photo:
                draft.pop("estimate")  # the estimate was made from the removed photo
            draft["revision"] += 1
            draft.update(updatedAt=now(), updatedBy=actor["name"])
            return draft

        store.mutate("intakes", key, change)
        store.remove_photo(photo)
        return Response(status_code=204)

    @api.post(f"{API}/intakes/{{key}}/photos/rate")
    def rate(key: str, body: RatePhotos, actor=Depends(staff)):
        draft = own_intake(key, actor)
        ensure_draft(draft)
        ids = body.photoIds if body.photoIds is not None else [p["photoId"] for p in draft["photos"]]
        results = {}
        for item in dict.fromkeys(ids):
            photo_id(draft["photos"], item)
            results[item] = photo_score(item, run_image("pawpularity", item))
        scored = [item for item in results.values() if item["status"] == "ok"]
        if scored:
            # Keep the scores on the draft so a reopened (shared) draft and publish can reuse them.
            # Derived data only: the revision and draftVersion stay, so teammates' saves do not conflict.
            saved = {item["photoId"]: item for item in scored}

            def keep(current):
                for photo in current["photos"]:
                    if photo["photoId"] in saved:
                        photo["photoScore"] = saved[photo["photoId"]]
                return current
            get_store().mutate("intakes", key, keep)
        best = max(scored, key=lambda item: item["displayScore"], default=None)
        return {"ratings": results, "suggestedCoverId": best["photoId"] if best else None,
                "suggestedCoverSource": {"source": "rule", "ruleId": "highest_photo_score"}}

    @api.post(f"{API}/intakes/{{key}}/estimate")
    def estimate(key: str, body: PhotoSelection, actor=Depends(staff)):
        draft = own_intake(key, actor)
        ensure_draft(draft)
        item = photo_id(draft["photos"], body.coverPhotoId)
        result = breed_score(item["photoId"], run_image("breed", item["photoId"]))
        response = {"breedModel": result, "speciesFromBreed": {"value": None, "sourceInfo": {"source": "rule"}},
                    "austinBreedSuggestion": None}
        if result["status"] == "ok":
            # Keep the latest estimate on the draft so a reopened (shared) draft and publish can reuse it.
            # Derived data only: the revision and draftVersion stay, so teammates' saves do not conflict.
            def keep(current):
                if any(p["photoId"] == item["photoId"] for p in current["photos"]):
                    current["estimate"] = response
                return current
            get_store().mutate("intakes", key, keep)
        return response

    @api.post(f"{API}/intakes/{{key}}/publish", status_code=201)
    def publish(key: str, body: Publish, actor=Depends(staff)):
        if key != body.intakeId or body.final.intakeDate > today():
            raise invalid("The intake ID or date is invalid.")
        store = get_store()
        draft = own_intake(key, actor)
        ensure_draft(draft)
        final = body.final
        if actor.get("workspaceId") and body.draftVersion != draft.get("draftVersion", 0):
            raise ApiError(409, "VERSION_CONFLICT", "A teammate saved this draft. Reload before publishing.")
        cover = final.coverPhotoId
        if cover:
            photo_id(draft["photos"], cover)
        stamp = now()
        # Every photo gets a score, not only the cover, so the edit page shows a rating for each one.
        # Scores from the intake's rating step are reused; only unrated photos call the model.
        photos = [{"photoId": p["photoId"], "uploadedAt": p["uploadedAt"],
                   "photoScore": p["photoScore"] if (p.get("photoScore") or {}).get("status") == "ok"
                   else photo_score(p["photoId"], run_image("pawpularity", p["photoId"]))}
                  for p in draft["photos"]]
        breed = breed_score(cover)
        cover_score = photo_score(cover)
        if cover:
            cover_score = photo_id(photos, cover)["photoScore"]
            # Reuse the draft's breed estimate when it was made from this cover
            stored = (draft.get("estimate") or {}).get("breedModel") or {}
            reuse = stored.get("photoId") == cover and stored.get("status") == "ok"
            breed = stored if reuse else breed_score(cover, run_image("breed", cover))
        values = final.predictionInput.model_dump()
        animal = {
            "id": key, "episodeId": key, "name": final.profile.name, "status": "in_care",
            "intakeDate": final.intakeDate.isoformat(), "exitDate": None, "exitReason": None, "hold": None,
            "daysInShelter": shelter_days(final.intakeDate.isoformat()), "intakeMonth": final.intakeDate.month,
            "predictionInput": values, "species": values["species"], "breed": values["breedAtIntake"],
            "isMixed": final.isMixed, "ageGroup": final.ageGroup,
            "ageGroupSource": "staff" if final.ageGroup else None,
            "profile": final.profile.model_dump(exclude={"name"}),
            "description": public_description(actor, final.description, final.descriptionSource, final.descriptionProof),
            "photos": photos, "coverPhotoId": cover,
            "predictions": {"photoScore": cover_score, "breed": breed}, "suggestions": [], "actionHistory": [],
            "createdAt": stamp, "updatedAt": stamp, "revision": 0, "updatedBy": actor["name"],
        }
        run_austin(animal)
        rules.evaluate(animal, stamp)
        store.publish(key, draft["revision"], animal,
                      [edit.model_dump() for edit in body.edits], stamp)
        return render(animal)

    def save_animal(store, key, new, revision):
        rules.evaluate(new, now())

        def commit(current):
            if current is None or current["revision"] != revision:
                raise ApiError(409, "VERSION_CONFLICT", "The record changed. Reload and retry.")
            return {**new, "revision": revision + 1, "updatedAt": now()}
        return store.mutate("animals", key, commit)

    @api.patch(f"{API}/animals/{{key}}")
    def update(key: str, body: Update, actor=Depends(staff)):
        store = get_store()
        a = load_animal(store, key)
        patch = body.model_dump(mode="json", exclude_unset=True)
        was_exited = a["status"] == "exited"
        # An exited animal only accepts an outcome change or a revert to in care
        if was_exited and ("status" not in patch or set(patch) - {"revision", "status", "exitReason", "exitDate"}):
            raise ApiError(409, "ANIMAL_ALREADY_EXITED", "This animal has already exited.")
        revision = a["revision"]
        if actor.get("workspaceId") and body.revision != revision:
            raise ApiError(409, "VERSION_CONFLICT", "A teammate changed this profile. Reload before saving.")
        a["updatedBy"] = actor["name"]
        if any(field in patch and patch[field] is None for field in ("name", "intakeDate", "isMixed", "status")):
            raise invalid("An edited required field cannot be empty.")
        if (patch.get("status") == "exited") != bool(patch.get("exitReason")):
            raise invalid("Recording an exit needs both status \"exited\" and an exit reason.")
        if "exitDate" in patch and patch.get("status") != "exited":
            raise invalid("An exit date can only be sent with status \"exited\".")
        for keyname in ("name", "intakeDate", "isMixed", "ageGroup", "status"):
            if keyname in patch:
                a[keyname] = patch[keyname]
        if "hold" in patch:
            hold = patch["hold"]
            a["hold"] = hold and {"reason": hold["reason"], "note": (hold.get("note") or "").strip() or None,
                                  "since": today().isoformat(), "setBy": actor["name"]}
        if a["status"] == "exited":
            a["exitDate"] = patch.get("exitDate") or today().isoformat()
            a["exitReason"], a["hold"] = patch["exitReason"], None
        elif was_exited:
            # Revert a recorded exit: back in care, and staff notes the exit closed are open again
            a["exitDate"], a["exitReason"] = None, None
            for item in a["suggestions"]:
                if (item["status"] == "dismissed" and item.get("resolvedBy") == "system"
                        and (item.get("sourceInfo") or {}).get("source") == "staff"):
                    item.update(status="open", resolvedBy=None)
        if a["status"] == "exited" or patch.get("hold"):
            for item in a["suggestions"]:
                if item["status"] == "open":  # close the to-do list when the animal leaves or goes on hold
                    item.update(status="dismissed", resolvedBy="system")
        endpoint = date.fromisoformat(a["exitDate"]) if a["exitDate"] else today()
        day = date.fromisoformat(a["intakeDate"])
        if not day <= endpoint <= today():
            raise invalid("Invalid intake or exit date.")
        if patch.get("predictionInput"):
            if patch["predictionInput"].get("breedAtIntake", a["breed"]) != a["breed"]:
                a["breedConfirmed"] = True  # staff set the breed themselves (confirm_breed_v1)
            a["predictionInput"].update(patch["predictionInput"])
            if not a["predictionInput"]["species"]:
                raise invalid("Species is required.")
        a["species"], a["breed"] = a["predictionInput"]["species"], a["predictionInput"]["breedAtIntake"]
        if "ageGroup" in patch:
            a["ageGroupSource"] = "staff" if a["ageGroup"] else None
        if patch.get("profile") is not None:
            a["profile"].update(patch["profile"])
        if patch.get("description") is not None:
            change = body.description
            if change.text != a["description"]["text"] or verified_draft(actor, change.text, change.descriptionProof):
                a["description"] = public_description(actor, change.text, change.source, change.descriptionProof)
        if "coverPhotoId" in patch and patch["coverPhotoId"] != a["coverPhotoId"]:
            cover = patch["coverPhotoId"]
            if cover:
                photo_id(a["photos"], cover)
            a["coverPhotoId"] = cover
            a["predictions"]["photoScore"] = photo_score(cover, run_image("pawpularity", cover) if cover else None)
            a["predictions"]["breed"] = breed_score(cover, run_image("breed", cover) if cover else None)
        a["daysInShelter"], a["intakeMonth"] = shelter_days(a["intakeDate"], a["exitDate"]), day.month
        run_austin(a)
        saved = render(save_animal(store, key, a, revision))
        return {**saved, **({"revision": revision + 1} if actor.get("workspaceId") else {})}

    @api.post(f"{API}/animals/{{key}}/photo")
    def replace_photo(key: str, file: UploadFile = File(...), revision: int | None = None, actor=Depends(staff)):
        store = get_store()
        a = load_animal(store, key)
        if actor.get("workspaceId") and revision != a["revision"]:
            raise ApiError(409, "VERSION_CONFLICT", "A teammate changed this profile. Reload before adding a photo.")
        if a["status"] == "exited":
            raise ApiError(409, "ANIMAL_ALREADY_EXITED", "This animal has already exited.")
        if len(a["photos"]) >= MAX_PHOTOS:
            raise invalid(f"An animal may contain at most {MAX_PHOTOS} photos.")
        data, mime = photo_data(file)
        uid = uuid4().hex
        score = photo_score(uid, model("pawpularity", files={"file": ("photo", data, mime)}))
        store.add_photo(uid, data, mime)
        a["photos"].append({"photoId": uid, "uploadedAt": now(), "photoScore": score})
        # Contract §5.4: the cover is unchanged unless the animal has none
        if not a["coverPhotoId"]:
            a["coverPhotoId"] = uid
            breed = breed_score(uid, model("breed", files={"file": ("photo", data, mime)}))
            a["predictions"].update({"photoScore": score, "breed": breed})
        a["updatedBy"] = actor["name"]
        try:
            save_animal(store, key, a, a["revision"])
        except ApiError:
            store.remove_photo(uid)
            raise
        return {"photoId": uid, "photoUrl": url_for(uid), "photoScore": score,
                **({"revision": a["revision"] + 1} if actor.get("workspaceId") else {})}

    @api.delete(f"{API}/animals/{{key}}/photos/{{photo}}")
    def delete_animal_photo(key: str, photo: str, revision: int | None = None, actor=Depends(staff)):
        store = get_store()
        a = load_animal(store, key)
        if actor.get("workspaceId") and revision != a["revision"]:
            raise ApiError(409, "VERSION_CONFLICT", "A teammate changed this profile. Reload before removing a photo.")
        if a["status"] == "exited":
            raise ApiError(409, "ANIMAL_ALREADY_EXITED", "This animal has already exited.")
        a["photos"].remove(photo_id(a["photos"], photo))
        if a["coverPhotoId"] == photo:
            # Same rule as the intake cover suggestion: the highest-scoring remaining photo
            scored = [p for p in a["photos"] if (p.get("photoScore") or {}).get("status") == "ok"]
            best = max(scored, key=lambda p: p["photoScore"]["displayScore"], default=None)
            cover = best["photoId"] if best else (a["photos"][0]["photoId"] if a["photos"] else None)
            a["coverPhotoId"] = cover
            a["predictions"]["photoScore"] = photo_score(cover, run_image("pawpularity", cover) if cover else None)
            a["predictions"]["breed"] = breed_score(cover, run_image("breed", cover) if cover else None)
        a["updatedBy"] = actor["name"]
        save_animal(store, key, a, a["revision"])
        store.remove_photo(photo)
        return {"coverPhotoId": a["coverPhotoId"],
                **({"revision": a["revision"] + 1} if actor.get("workspaceId") else {})}

    @api.post(f"{API}/animals/{{key}}/suggestions", dependencies=access, status_code=201)
    def suggest(key: str, body: Suggestion):
        store = get_store()
        a = load_animal(store, key)
        if len(a["suggestions"]) >= 100:
            raise invalid("This animal has reached the suggestion limit.")
        item = {**body.model_dump(), "id": uuid4().hex, "status": "open", "resolvedBy": None,
                "sourceInfo": {"source": "staff", "updatedAt": now()}, "createdAt": now()}
        a["suggestions"].append(item)
        save_animal(store, key, a, a["revision"])
        return {"suggestion": item, "actionLog": None}

    @api.patch(f"{API}/animals/{{key}}/suggestions/{{sid}}")
    def resolve(key: str, sid: str, body: ResolveSuggestion, actor=Depends(staff)):
        store = get_store()
        a = load_animal(store, key)
        item = next((s for s in a["suggestions"] if s["id"] == sid), None)
        if item is None:
            raise ApiError(404, "SUGGESTION_NOT_FOUND", "Suggestion not found.")
        if body.expectedStatus is not None and item["status"] != body.expectedStatus:
            raise ApiError(409, "SUGGESTION_CONFLICT", "Suggestion changed.", suggestion=item)
        if body.status == item["status"]:
            return {"suggestion": item, "actionLog": None}
        # Contract §5.5: open -> done | dismissed and done -> open only; nothing the BFF closed itself
        if item["resolvedBy"] == "system" or body.status not in ALLOWED[item["status"]]:
            raise ApiError(409, "SUGGESTION_CONFLICT", f'This suggestion is already {item["status"]}.', suggestion=item)
        rule_id = item["sourceInfo"].get("ruleId")
        snoozed, links = set(a.get("ruleSnoozed") or []), dict(a.get("completionLogs") or {})
        item.update({"status": body.status, "resolvedBy": None if body.status == "open" else "staff"})
        log = None
        if body.status == "open":
            # Unchecking reverts the check: drop its log entry and its effect
            a["actionHistory"] = [x for x in a["actionHistory"] if x["id"] != links.pop(sid, None)]
            snoozed.discard(rule_id)
            if rule_id == "confirm_breed_v1":
                a["breedConfirmed"] = False
        else:
            log = {"id": uuid4().hex, "staff": actor["name"], "date": today().isoformat(),
                   "description": f"{body.status.title()}: {item['message']}"}
            a["actionHistory"] = [log, *a["actionHistory"]][:100]
            if body.status == "done":
                links[sid] = log["id"]
                if rule_id == "confirm_breed_v1":
                    a["breedConfirmed"] = True
            if rule_id:
                snoozed.add(rule_id)  # do not re-suggest until the condition clears
        a["ruleSnoozed"], a["completionLogs"] = sorted(snoozed - {None}), links
        save_animal(store, key, a, a["revision"])
        return {"suggestion": item, "actionLog": log}

    @api.get(f"{API}/models", dependencies=access)
    def catalog():
        return json.loads(CATALOG.read_text(encoding="utf-8"))

    @api.get(f"{API}/shelter")
    def get_shelter(actor=Depends(staff)):
        return get_store().get("config", "shelter") or {
            **dict.fromkeys(SHELTER_FIELDS), "name": actor.get("organizationName"),
        }

    @api.put(f"{API}/shelter", dependencies=access)
    def save_shelter(body: Shelter):
        return get_store().mutate("config", "shelter", lambda _: {**body.model_dump(), "updatedAt": now()})

    @api.get(f"{API}/monitoring/services", dependencies=access)
    def service_health():
        start = time.monotonic()
        statuses = {}
        status_code = None
        try:
            rsp = api.state.gateway.get("/api/ready", timeout=5)
            status_code, statuses = rsp.status_code, rsp.json().get("models", {})
        except (httpx.HTTPError, ValueError):
            pass
        def status(key, name, ready):
            return {"key": key, "name": name, "status": "unknown" if ready is None else "up" if ready else "down",
                    "httpStatus": status_code if key != "bff" else 200,
                    "latencyMs": round((time.monotonic() - start) * 1000) if key != "bff" else 0,
                    "healthMeaning": "process_alive" if key == "bff" else "models_loaded",
                    "latencyIncludesColdStart": False, "detail": None}
        return {"checkedAt": now(), "services": [
            status("austin", "Austin model VM", statuses.get("austin")),
            status("moduleApi", "Breed and Pawpularity model VMs",
                   all(statuses.get(k, False) for k in ("breed", "pawpularity")) if statuses else None),
            status("bff", "FurCast Firebase BFF", True),
        ]}

    @api.get(f"{API}/monitoring/predictions", dependencies=access)
    def distribution():
        animals = [a["predictions"] for a in all_animals() if a["status"] == "in_care"]

        def hist(key, field, edges):
            values = [p[key][field] for p in animals if p[key]["status"] == "ok" and p[key][field] is not None]
            counts = [0] * (len(edges) - 1)
            for value in values:
                i = next((i for i, limit in enumerate(edges[1:]) if value < limit), len(counts) - 1)
                counts[i] += 1
            return {"binEdges": edges, "counts": counts}

        return {"asOf": today().isoformat(), "inCare": len(animals),
                "statusCounts": {k: {s: sum(p[k]["status"] == s for p in animals) for s in STATUSES}
                                 for k in ("adoption30d", "remainingStay", "photoScore")},
                "histograms": {"pAdoptNext30": hist("adoption30d", "pAdoptNext30", [0, .2, .4, .6, .8, 1]),
                               "remainingStayDays": {**hist("remainingStay", "estimatedDays", [0, 15, 30, 45, 60, 90]),
                                                     "lowerBoundOnly": sum(p["remainingStay"]["exceedsPredictionWindow"] is True for p in animals)},
                               "photoScore": hist("photoScore", "displayScore", [0, 20, 40, 60, 80, 100])}}

    @api.get(f"{API}/monitoring/feedback", dependencies=access)
    def feedback(window: str = "all_time"):
        if window not in {"recent", "all_time"}:
            raise invalid("Invalid feedback window.")
        since = (today() - timedelta(days=30)).isoformat()
        records = [r for r in all_records("intakes") if r["status"] == "published"
                   and (window == "all_time" or r["publishedAt"][:10] >= since)]
        edits = {}
        for field in ("breed", "species", "isMixed", "coverPhoto"):
            count = sum(any(e["field"] == field and e["aiValue"] != e["finalValue"] for e in r["edits"])
                        for r in records)
            edits[field] = {"edited": count, "total": len(records), "rate": count / len(records) if records else None}
        suggestions = [s for a in all_animals() for s in a["suggestions"]
                       if window == "all_time" or s["createdAt"][:10] >= since]
        return {"window": window, "publishedIntakes": len(records), "edits": edits,
                "suggestions": {kind: {s: sum(r["status"] == s and r["sourceInfo"]["source"] == kind
                                            for r in suggestions) for s in ("done", "open", "dismissed")}
                                for kind in ("rule", "staff")}}

    return api


app = build_app()
