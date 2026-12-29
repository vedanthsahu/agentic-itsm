"""Who gets into the AI API. The admin API creates the logins; this API can only check them."""
import asyncio
import base64
import datetime

import jwt
import pytest
from bson import ObjectId
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from utils.login import LoginCheck

APP = "http://localhost:4200"
LOG_KEY = "k" * 16 + "0123456789abcdef"


def new_key(curve=ec.SECP256R1()):
    key = ec.generate_private_key(curve)
    public = key.public_key().public_bytes(serialization.Encoding.DER,
                                           serialization.PublicFormat.SubjectPublicKeyInfo)
    return key, base64.b64encode(public).decode()


KEY, PUBLIC_KEY = new_key()


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def new_token(key=KEY, algorithm="ES256", **changes):
    claims = {"sub": "u1", "sid": "s1", "iss": "agentic-itsm", "aud": "agentic-itsm",
              "exp": now() + datetime.timedelta(minutes=15)}
    return jwt.encode({name: value for name, value in (claims | changes).items() if value is not None}, key, algorithm)


@pytest.fixture
def login():
    return LoginCheck(PUBLIC_KEY, APP, LOG_KEY)


def test_reads_a_login_created_with_the_private_key(login):
    assert login.read_token(new_token()) == "s1"


@pytest.mark.parametrize("token", [
    None, "", "abc",
    new_token(new_key()[0]),
    new_token(exp=now() - datetime.timedelta(seconds=1)),
    new_token(exp=None),
    new_token(iss="other"),
    new_token(aud="other"),
    new_token(sid=None),
    new_token(None, "none"),
    # The public key is no secret, so nobody may use it as a password
    new_token(PUBLIC_KEY, "HS256"),
], ids=["nothing", "empty", "text", "other key", "expired", "never expires", "other issuer", "other audience",
        "no session", "no signature", "signed with a password"])
def test_refuses_any_other_token(login, token):
    assert login.read_token(token) is None


@pytest.mark.parametrize("key, app_url, problem", [
    ("", APP, "LOGIN_PUBLIC_KEY"),
    ("abc", APP, "LOGIN_PUBLIC_KEY"),
    (new_key(ec.SECP384R1())[1], APP, "LOGIN_PUBLIC_KEY"),
    (PUBLIC_KEY, "http://app.example.com", "APP_URL"),
    (PUBLIC_KEY, "https://app.example.com/", "APP_URL"),
    (PUBLIC_KEY, "app.example.com", "APP_URL"),
])
def test_does_not_start_with_wrong_settings(key, app_url, problem):
    with pytest.raises(ValueError, match=problem):
        LoginCheck(key, app_url)


@pytest.mark.parametrize("app_url, cookie", [
    (APP, "itsm_access"), ("http://127.0.0.1:4200", "itsm_access"), ("https://app.example.com", "__Host-itsm_access")])
def test_uses_the_same_cookie_as_the_admin_api(app_url, cookie):
    assert LoginCheck(PUBLIC_KEY, app_url).cookie == cookie


@pytest.fixture
def records(monkeypatch):
    """One person with one open session. Tests change the records before asking."""
    import utils.login
    user = {"_id": ObjectId(), "user_id": "u1", "user_email": "ann@example.com", "tenant_id": "t1", "roles": ["user"],
            "is_active": True, "is_deleted": False}
    session = {"_id": ObjectId(), "user_id": user["_id"], "version": 0, "expires_at": now() + datetime.timedelta(days=1)}

    class Collection:
        def __init__(self, record): self.record = record
        async def find_one(self, query): return self.record if query == {"_id": self.record["_id"]} else None

    monkeypatch.setattr(utils.login, "get_database",
                        lambda: {"users": Collection(user), "sessions": Collection(session)})
    return user, session


def find(login, session):
    return asyncio.run(login.find_user(str(session["_id"])))


def test_finds_the_person_behind_a_session(login, records):
    user = find(login, records[1])
    assert (user.user_id, user.email, user.tenant_id, user.roles) == ("u1", "ann@example.com", "t1", ("user",))
    assert user.session_id == str(records[1]["_id"])


def test_reads_dates_as_mongodb_returns_them(login, records):
    """without a time zone, in UTC."""
    records[1]["expires_at"] = (now() + datetime.timedelta(minutes=1)).replace(tzinfo=None)
    assert find(login, records[1])
    records[1]["expires_at"] = (now() - datetime.timedelta(minutes=1)).replace(tzinfo=None)
    assert find(login, records[1]) is None


@pytest.mark.parametrize("person, change", [
    (False, {"ended_at": now()}),
    (False, {"version": 1}),
    (True, {"session_version": 1}),
    (True, {"is_active": False}),
    (True, {"is_deleted": True}),
], ids=["logged out", "other version", "password was reset", "disabled", "deleted"])
def test_a_session_stops_working_at_once(login, records, person, change):
    assert find(login, records[1])
    records[0 if person else 1].update(change)
    assert find(login, records[1]) is None


@pytest.mark.parametrize("session_id", [str(ObjectId()), "not-an-id"])
def test_an_unknown_session_belongs_to_nobody(login, records, session_id):
    assert asyncio.run(login.find_user(session_id)) is None


# --- The guard in front of every endpoint ---

@pytest.fixture
def client(login, records):
    """An API with one public, one ordinary and one log endpoint. `session` holds the login cookie."""
    from fastapi import Depends, FastAPI, WebSocket
    from fastapi.testclient import TestClient
    from utils.login import LoggedInUser, RequireLogin, current_user
    app = FastAPI()
    app.add_middleware(RequireLogin, login=login)

    @app.get("/health")
    def health(): return "ok"

    @app.api_route("/me", methods=["GET", "POST"])
    def me(user: LoggedInUser = Depends(current_user)): return user.email

    @app.post("/cloudwatchlogs-ingest")
    def ingest(): return "stored"

    @app.websocket("/socket")
    async def socket(connection: WebSocket):
        await connection.accept()
        await connection.send_text(connection.state.user.email)

    client = TestClient(app)
    client.session = {"Cookie": f"itsm_access={new_token(sid=str(records[1]['_id']))}"}
    return client


def test_health_is_public(client):
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("path", ["/me", "/unknown", "/docs", "/openapi.json", "/health/", "/health/../me"])
def test_everything_else_needs_a_login(client, path):
    response = client.get(path, follow_redirects=False)
    assert response.status_code == 401
    assert response.json()["message"] == response.json()["detail"] == "Please log in."


def test_the_endpoint_learns_who_is_asking(client):
    assert client.get("/me", headers=client.session).json() == "ann@example.com"


def test_a_login_that_ended_is_refused(client, records):
    records[1]["ended_at"] = now()
    assert client.get("/me", headers=client.session).status_code == 401


@pytest.mark.parametrize("origin, status", [
    (APP, 200), (None, 403), ("null", 403), ("https://evil.example.com", 403), (APP + ".evil.example.com", 403)])
def test_other_websites_cannot_change_anything(client, origin, status):
    headers = client.session | ({"Origin": origin} if origin else {})
    assert client.post("/me", headers=headers).status_code == status


def test_a_socket_needs_a_login_from_the_app(client):
    from starlette.websockets import WebSocketDisconnect
    for headers in ({}, {"Origin": APP}, client.session, client.session | {"Origin": "https://evil.example.com"}):
        with pytest.raises(WebSocketDisconnect), client.websocket_connect("/socket", headers=headers):
            pass
    with client.websocket_connect("/socket", headers=client.session | {"Origin": APP}) as socket:
        assert socket.receive_text() == "ann@example.com"


def test_logs_are_sent_with_a_key_instead_of_a_login(client):
    def send(headers): return client.post("/cloudwatchlogs-ingest", headers=headers).status_code
    assert send({"Authorization": f"Bearer {LOG_KEY}"}) == 200
    for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": LOG_KEY}, client.session | {"Origin": APP},
                    {"Authorization": "Bearer schlüssel".encode()}):
        assert send(headers) == 401


def test_the_log_key_opens_nothing_else(client):
    assert client.get("/me", headers={"Authorization": f"Bearer {LOG_KEY}"}).status_code == 401


def test_without_a_log_key_no_logs_are_accepted():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from utils.login import RequireLogin
    app = FastAPI()
    app.add_middleware(RequireLogin, login=LoginCheck(PUBLIC_KEY, APP))
    for headers in ({}, {"Authorization": "Bearer "}, {"Authorization": "Bearer"}):
        assert TestClient(app).post("/cloudwatchlogs-ingest", headers=headers).status_code == 401


def test_a_short_log_key_is_refused_at_start():
    with pytest.raises(ValueError, match="LOG_INGEST_KEY"):
        LoginCheck(PUBLIC_KEY, APP, "short")
