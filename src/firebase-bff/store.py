"""Firebase Admin access and staff authorization for the FurCast BFF."""

import logging
import os
import time
from copy import copy
from uuid import uuid4

import firebase_admin
from firebase_admin import auth, firestore
from firebase_admin.exceptions import FirebaseError
from google.cloud.firestore_v1.base_query import FieldFilter
from google.cloud import storage

log = logging.getLogger("uvicorn.error")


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
        # Bill GCS to the bucket's own project explicitly, whatever GOOGLE_CLOUD_QUOTA_PROJECT
        # is set to (a project without billing makes GCS return 403).
        self.bucket = storage.Client(
            project=storage_project, client_options={"quota_project_id": storage_project}
        ).bucket(bucket_name)
        self.root = self.db.collection("furcast").document("staff")

    def verified_account(self, token):
        try:
            # Tolerate small clock drift (e.g. Docker VM after host sleep); otherwise a fresh
            # token can be rejected as "used too early".
            claims = auth.verify_id_token(token, app=self.app, check_revoked=True, clock_skew_seconds=10)
        except (ValueError, auth.InvalidIdTokenError, auth.ExpiredIdTokenError, auth.RevokedIdTokenError,
                auth.UserDisabledError) as exc:
            # Log only the failure class and reason, never the token itself.
            log.warning("ID token rejected: %s: %s", type(exc).__name__, exc)
            raise ApiError(401, "UNAUTHORIZED", "Sign in with an authorized staff account.") from exc
        if claims.get("email_verified") is not True or not claims.get("uid"):
            raise ApiError(403, "UNAUTHORIZED", "Verify your email address before continuing.")
        return claims

    def organization(self, uid):
        return self.db.collection("furcast").document("organizations").collection("workspaces").document(uid)

    def memberships(self, uid):
        return self.db.collection("furcast").document("organizations").collection("accounts").document(uid)

    def invite(self, workspace, email):
        code = uuid4().hex
        issued = time.time()
        expires = int(issued) + 7 * 86400
        self.organization(workspace).collection("invitations").document(code).create(
            {"email": email, "issuedAt": issued, "expiresAt": expires, "status": "pending"})
        return {"code": code, "expiresAt": expires}

    def accept_invite(self, token, workspace, code):
        claims = self.verified_account(token)
        email = claims.get("email", "").casefold()
        uid = claims["uid"]
        org = self.organization(workspace)
        invitation = org.collection("invitations").document(code)
        member = org.collection("members").document(uid)
        index = self.memberships(uid)

        @firestore.transactional
        def accept(transaction):
            org_info = org.get(transaction=transaction).to_dict()
            entry = invitation.get(transaction=transaction).to_dict()
            existing = member.get(transaction=transaction).to_dict()
            account = index.get(transaction=transaction).to_dict() or {}
            if not org_info or not entry or not email or entry["email"] != email:
                raise ApiError(404, "INVITE_UNAVAILABLE", "This invitation is unavailable for your verified email.")
            active = bool(existing and existing.get("role") == "Staff")
            if entry["status"] == "accepted" and entry.get("acceptedBy") == uid and (active or uid == workspace):
                return
            if (entry["status"] != "pending" or entry["expiresAt"] <= time.time()
                    or (existing and existing.get("revokedAt", 0) >= entry["issuedAt"])):
                raise ApiError(404, "INVITE_UNAVAILABLE", "This invitation has expired or already been used.")
            if uid != workspace:
                transaction.set(member, {"email": email, "role": "Staff"})
                transaction.set(index, {**account, workspace: True})
            transaction.update(invitation, {"status": "accepted", "acceptedBy": uid})

        accept(self.db.transaction())

    def members(self, workspace):
        members = self.organization(workspace).collection("members").stream()
        return [{"uid": member.id, **data} for member in members if (data := member.to_dict()).get("role") == "Staff"]

    def remove_member(self, workspace, uid):
        member = self.organization(workspace).collection("members").document(uid)
        index = self.memberships(uid)

        @firestore.transactional
        def remove(transaction):
            account = index.get(transaction=transaction).to_dict() or {}
            account.pop(workspace, None)
            transaction.set(index, account)
            transaction.set(member, {"revokedAt": time.time()})

        remove(self.db.transaction())

    def register(self, token, name):
        from google.api_core.exceptions import AlreadyExists

        claims = self.verified_account(token)
        try:
            self.organization(claims["uid"]).create({"name": name})
        except AlreadyExists:
            pass

    def staff(self, token, selected=None):
        claims = self.verified_account(token)
        uid = claims["uid"]
        legacy = claims.get("staff") is True
        actor = {"uid": uid, "name": claims.get("name") or claims.get("email") or "Staff",
                 "role": "Staff", "legacy": legacy}
        if selected in (None, "legacy") and legacy:
            return actor
        if selected == "legacy":
            raise ApiError(403, "WORKSPACE_REQUIRED", "Choose a workspace you have access to.")
        if selected is None:
            if self.organization(uid).get().exists:
                selected = uid
            else:
                account = self.memberships(uid).get().to_dict() or {}
                selected = next(iter(account), None)
        if selected:
            org = self.organization(selected)
            workspace = org.get()
            member = {} if selected == uid else org.collection("members").document(uid).get().to_dict() or {}
            if workspace.exists and (selected == uid or member.get("role") == "Staff"):
                return {**actor, "role": "Owner" if selected == uid else "Staff",
                        "workspaceId": selected, "organizationName": workspace.get("name")}
        raise ApiError(403, "WORKSPACE_REQUIRED", "Choose a workspace you have access to or create one.")

    def workspaces(self, uid, legacy):
        account = self.memberships(uid).get().to_dict() or {}
        result = [{"id": "legacy", "name": "Staff workspace"}] if legacy else []
        for key in dict.fromkeys([uid, *account]):
            ref = self.organization(key)
            workspace = ref.get()
            if workspace.exists:
                profile = ref.collection("config").document("shelter").get().to_dict() or {}
                result.append({"id": key, "name": profile.get("name") or workspace.get("name")})
        return result

    def scoped(self, workspace_id):
        scoped = copy(self)
        scoped.root = self.organization(workspace_id)
        return scoped

    def scopes(self):
        """The legacy staff root plus every workspace, for jobs that span all records."""
        workspaces = self.db.collection("furcast").document("organizations").collection("workspaces")
        return [self, *(self.scoped(entry.id) for entry in workspaces.select([]).stream())]

    def ref(self, collection, key):
        return self.root.collection(collection).document(key)

    def get(self, collection, key):
        return self.ref(collection, key).get().to_dict()

    def list(self, collection, limit):
        return [entry.to_dict() for entry in self.root.collection(collection).limit(limit).stream()]

    def list_drafts(self, limit):
        query = self.root.collection("intakes").where(filter=FieldFilter("status", "==", "draft"))
        return [entry.to_dict() for entry in query.limit(limit).stream()]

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
                raise ApiError(409, "VERSION_CONFLICT", "The draft changed. Reload before publishing.")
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
