"""Who is asking. The admin API logs people in and signs a cookie. This API only has the public key, so it can check a
login but not create one."""
import base64
import datetime
import hmac
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlsplit

import jwt
from bson import ObjectId
from cryptography.hazmat.primitives.asymmetric.ec import SECP256R1, EllipticCurvePublicKey
from cryptography.hazmat.primitives.serialization import load_der_public_key
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.websockets import WebSocket

from utils.database import get_database

# The admin API uses the same values in login-tokens.ts and login-cookies.ts
NAME = "agentic-itsm"
COOKIE = "itsm_access"

MIN_KEY_LENGTH = 32


@dataclass(frozen=True)
class LoggedInUser:
    user_id: str
    email: str
    tenant_id: str
    roles: tuple[str, ...]
    session_id: str


class LoginCheck:
    def __init__(self, public_key: str, app_url: str, log_key: str = ""):
        if not _is_safe(app_url):
            raise ValueError("APP_URL must look like https://app.example.com, without a path. Only localhost may use http.")
        if log_key and len(log_key) < MIN_KEY_LENGTH:
            raise ValueError(f"LOG_INGEST_KEY must be a random value of at least {MIN_KEY_LENGTH} characters.")
        self.public_key = _read_key(public_key)
        self.app_url = app_url
        self.log_key = log_key
        self.cookie = f"__Host-{COOKIE}" if app_url.startswith("https:") else COOKIE

    def read_token(self, token: Optional[str]) -> Optional[str]:
        """The session this token was made for, or None if it is not valid."""
        if not token:
            return None
        try:
            return jwt.decode(token, self.public_key, algorithms=["ES256"], issuer=NAME, audience=NAME,
                              options={"require": ["exp", "sid"]})["sid"]
        except jwt.InvalidTokenError:
            return None

    async def find_user(self, session_id: str) -> Optional[LoggedInUser]:
        """Asks the database each time, so that logging out or disabling a person works at once."""
        if not ObjectId.is_valid(session_id):
            return None
        db = get_database()
        session = await db["sessions"].find_one({"_id": ObjectId(session_id)})
        if not session or session.get("ended_at") or _utc(session["expires_at"]) <= _utc(None):
            return None
        user = await db["users"].find_one({"_id": session["user_id"]})
        if not user or user.get("is_deleted") is not False or user.get("is_active") is False:
            return None
        # A password reset raises the number of the person, which ends all older sessions
        if session.get("version") != (user.get("session_version") or 0):
            return None
        return LoggedInUser(user_id=user["user_id"], email=user["user_email"], tenant_id=user["tenant_id"],
                            roles=tuple(user.get("roles") or ()), session_id=session_id)


def _read_key(text: str) -> EllipticCurvePublicKey:
    try:
        key = load_der_public_key(base64.b64decode(text, validate=True))
    except ValueError:
        key = None
    if not isinstance(key, EllipticCurvePublicKey) or not isinstance(key.curve, SECP256R1):
        raise ValueError("LOGIN_PUBLIC_KEY is missing or not a P-256 key. "
                         "Print it with: npm run --silent public-key (in frontend/server)")
    return key


def _is_safe(app_url: str) -> bool:
    """Login cookies must not travel unencrypted, so http is only accepted on the same computer."""
    url = urlsplit(app_url)
    local = url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1")
    return bool(url.netloc) and app_url == f"{url.scheme}://{url.netloc}" and (url.scheme == "https" or local)


def _utc(moment: Optional[datetime.datetime]) -> datetime.datetime:
    """MongoDB returns UTC without saying so. None means now."""
    if moment is None:
        return datetime.datetime.now(datetime.timezone.utc)
    return moment if moment.tzinfo else moment.replace(tzinfo=datetime.timezone.utc)


# Everything else needs a login, so a new endpoint cannot be left open by mistake
PUBLIC_PATHS = {"/", "/health", "/health/ready"}
# Called by a log forwarder, which has no login. It sends "Authorization: Bearer <LOG_INGEST_KEY>".
LOG_PATHS = {"/cloudwatchlogs-ingest", "/cloudwatchlogs-incidents"}
READS = {"GET", "HEAD", "OPTIONS"}


class RequireLogin:
    """Stands in front of all endpoints, the voice server and the API documentation."""

    def __init__(self, app: ASGIApp, login: LoginCheck):
        self.app, self.login = app, login

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket") and scope["path"] not in PUBLIC_PATHS:
            connection = HTTPConnection(scope)
            if scope["path"] in LOG_PATHS:
                refusal = None if self._has_log_key(connection) else (401, "A valid key is required.")
            else:
                refusal = await self._check(connection)
            if refusal:
                return await _refuse(scope, receive, send, *refusal)
        await self.app(scope, receive, send)

    def _has_log_key(self, connection: HTTPConnection) -> bool:
        sent, key = connection.headers.get("authorization", ""), self.login.log_key
        return bool(key) and hmac.compare_digest(sent.encode(), f"Bearer {key}".encode())

    async def _check(self, connection: HTTPConnection) -> Optional[tuple[int, str]]:
        """Remembers who is asking, or returns why the request is refused."""
        session_id = self.login.read_token(connection.cookies.get(self.login.cookie))
        user = await self.login.find_user(session_id) if session_id else None
        if not user:
            return 401, "Please log in."
        # Browsers name the website that sent the request. Others must not act in the name of a logged-in visitor.
        if connection.scope.get("method") not in READS and connection.headers.get("origin") != self.login.app_url:
            return 403, f"This request must come from {self.login.app_url}."
        connection.scope["state"] = {**connection.scope.get("state", {}), "user": user}
        return None


async def _refuse(scope: Scope, receive: Receive, send: Send, status: int, message: str) -> None:
    if scope["type"] == "websocket":
        await WebSocket(scope, receive, send).close(code=1008)
    else:
        await JSONResponse({"detail": message, "message": message}, status)(scope, receive, send)


def current_user(connection: HTTPConnection) -> LoggedInUser:
    """For endpoints: `user: LoggedInUser = Depends(current_user)`"""
    return connection.state.user
