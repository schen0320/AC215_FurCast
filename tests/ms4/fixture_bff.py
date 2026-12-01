"""Run the production BFF with test storage and a real HTTP gateway."""

from app import build_app
from identity import STAFF_TOKEN, UID
from store import ApiError
from test_api import MemoryStore


class SystemTestStore(MemoryStore):
    def staff(self, token):
        if token != STAFF_TOKEN:
            raise ApiError(401, "UNAUTHORIZED", "Invalid test token.")
        return {"uid": UID, "name": "Test Staff", "role": "Staff"}


app = build_app(store_factory=SystemTestStore)
