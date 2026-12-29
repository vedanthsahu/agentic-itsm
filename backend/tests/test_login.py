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
    return LoginCheck(PUBLIC_KEY, APP)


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
