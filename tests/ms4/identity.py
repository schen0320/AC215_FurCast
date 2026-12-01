"""Identity fixture shared by the isolated BFF and browser test."""

from base64 import urlsafe_b64encode
from datetime import datetime, timezone
import json
import math


EMAIL = "staff@example.test"
PASSWORD = "fixture-password"
UID = "ms4-staff"
EXPIRES = datetime(2100, 1, 1, tzinfo=timezone.utc)


def jwt_part(value):
    return urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")


STAFF_TOKEN = (
    jwt_part({"alg": "RS256", "typ": "JWT"})
    + "."
    + jwt_part({"sub": UID, "user_id": UID, "iat": 1767225600, "auth_time": 1767225600,
                "exp": int(EXPIRES.timestamp()), "email": EMAIL, "email_verified": True,
                "staff": True, "firebase": {"sign_in_provider": "password"}})
    + ".fixture-only"
)


def firebase_response(route):
    path = route.request.url.split("?", 1)[0]
    ttl = str(math.floor((EXPIRES - datetime.now(timezone.utc)).total_seconds()))
    headers = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*"}
    if route.request.method == "OPTIONS":
        route.fulfill(status=204, headers={**headers, "Access-Control-Allow-Methods": "POST"})
    elif path.endswith(":signInWithPassword"):
        if route.request.post_data_json.get("email") != EMAIL or route.request.post_data_json.get("password") != PASSWORD:
            route.fulfill(status=400, headers=headers, json={"error": {"message": "INVALID_LOGIN_CREDENTIALS"}})
            return
        route.fulfill(headers=headers, json={"localId": UID, "email": EMAIL, "idToken": STAFF_TOKEN,
                                           "refreshToken": "test-refresh-token", "expiresIn": ttl})
    elif path.endswith(":lookup"):
        route.fulfill(headers=headers, json={"users": [
            {"localId": UID, "email": EMAIL, "emailVerified": True, "displayName": "Test Staff",
             "providerUserInfo": [{"providerId": "password", "rawId": EMAIL, "email": EMAIL}]},
        ]})
    elif path.endswith("/token"):
        route.fulfill(headers=headers, json={"access_token": STAFF_TOKEN, "id_token": STAFF_TOKEN,
                                           "refresh_token": "test-refresh-token", "user_id": UID,
                                           "expires_in": ttl, "token_type": "Bearer"})
    else:
        route.abort()
