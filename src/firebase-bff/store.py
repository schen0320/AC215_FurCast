"""Firebase Admin access and staff authorization for the FurCast BFF."""

import os

import firebase_admin
from firebase_admin import auth, firestore
from firebase_admin.exceptions import FirebaseError
from google.cloud import storage


class ApiError(Exception):
    def __init__(self, status, code, message, **extra):
        self.status = status
        self.payload = {"error": {"code": code, "message": message}, **extra}


class FirebaseStore:
    def __init__(self):
        project = os.environ["FURCAST_FIREBASE_PROJECT_ID"]
        bucket_name = os.environ["FURCAST_GCS_BUCKET"]
        storage_project = os.getenv("FURCAST_GCS_PROJECT_ID") or project
        self.app = firebase_admin.initialize_app(options={"projectId": project})
        self.db = firestore.client(self.app)
        self.bucket = storage.Client(project=storage_project).bucket(bucket_name)
        self.root = self.db.collection("furcast").document("staff")

    def staff(self, token):
        try:
            claims = auth.verify_id_token(token, app=self.app, check_revoked=True)
        except (ValueError, auth.InvalidIdTokenError, auth.ExpiredIdTokenError, auth.RevokedIdTokenError,
                auth.UserDisabledError) as exc:
            raise ApiError(401, "UNAUTHORIZED", "Sign in with an authorized staff account.") from exc
        if claims.get("staff") is not True or claims.get("email_verified") is not True:
            raise ApiError(403, "UNAUTHORIZED", "A verified staff account is required.")
        return {"uid": claims["uid"], "name": claims.get("name") or claims.get("email") or "Staff", "role": "Staff"}

    def ref(self, collection, key):
        return self.root.collection(collection).document(key)

    def get(self, collection, key):
        return self.ref(collection, key).get().to_dict()

    def list(self, collection, limit):
        return [entry.to_dict() for entry in self.root.collection(collection).limit(limit).stream()]

    def create(self, collection, key, body):
        self.ref(collection, key).create(body)

    def mutate(self, collection, key, change):
        ref = self.ref(collection, key)

        @firestore.transactional
        def update(transaction):
            current = ref.get(transaction=transaction).to_dict()
            result = change(current)
            transaction.set(ref, result)
            return result

        return update(self.db.transaction())

    def publish(self, key, expected_revision, animal, edits, stamp):
        intake = self.ref("intakes", key)
        record = self.ref("animals", key)

        @firestore.transactional
        def commit(transaction):
            draft = intake.get(transaction=transaction).to_dict()
            if draft is None:
                raise ApiError(404, "INTAKE_NOT_FOUND", "Intake draft not found.")
            if draft["status"] != "draft":
                raise ApiError(409, "INTAKE_ALREADY_PUBLISHED", "This intake is already published.")
            if draft["revision"] != expected_revision:
                raise ApiError(409, "VALIDATION_ERROR", "The draft changed. Reload before publishing.")
            transaction.create(record, animal)
            transaction.update(intake, {"status": "published", "edits": edits, "publishedAt": stamp})

        commit(self.db.transaction())

    def add_photo(self, key, data, mime):
        self.bucket.blob(f"furcast/{key}").upload_from_string(data, content_type=mime, if_generation_match=0)

    def remove_photo(self, key):
        from google.api_core.exceptions import NotFound
        try:
            self.bucket.blob(f"furcast/{key}").delete()
        except NotFound:
            pass

    def photo(self, key):
        from google.api_core.exceptions import NotFound
        blob = self.bucket.blob(f"furcast/{key}")
        try:
            blob.reload()
            return blob.download_as_bytes(if_generation_match=blob.generation), blob.content_type
        except NotFound as exc:
            raise ApiError(404, "PHOTO_NOT_FOUND", "Photo not found.") from exc


def upstream_auth_error():
    return ApiError(503, "INTERNAL_ERROR", "Identity verification is temporarily unavailable.")


AUTH_FAILURES = (FirebaseError,)
