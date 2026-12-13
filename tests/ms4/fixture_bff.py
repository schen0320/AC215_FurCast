"""Run the production BFF with test storage and a real HTTP gateway."""

from app import build_app
from identity import STAFF_TOKEN, UID
from store import ApiError
from test_api import MemoryStore


class SystemTestStore(MemoryStore):
    def staff(self, token, selected=None):
        if token != STAFF_TOKEN:
            raise ApiError(401, "UNAUTHORIZED", "Invalid test token.")
        if selected not in (None, "legacy"):
            raise ApiError(403, "WORKSPACE_REQUIRED", "Choose a workspace you have access to.")
        return {"uid": UID, "name": "Test Staff", "role": "Staff", "legacy": True}


app = build_app(store_factory=SystemTestStore)
