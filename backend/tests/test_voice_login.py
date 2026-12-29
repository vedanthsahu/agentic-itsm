"""Voice calls over a real Socket.IO connection. Only the connection to OpenAI is replaced."""
import asyncio
import datetime
import socket as sockets

import pytest
import socketio
import uvicorn

from test_login import APP, client, login, records  # noqa: F401 (fixtures)


@pytest.fixture
def voice(monkeypatch, login, records):  # noqa: F811
    """Runs a test function against a running voice server."""
    monkeypatch.setenv("OPENAI_API_KEY", "not-a-key")
    import api.listen as listen
    from fastapi import FastAPI
    from utils.login import RequireLogin

    async def no_openai(self): ...
    monkeypatch.setattr(listen.Session, "connect_openai", no_openai)
    monkeypatch.setattr(listen, "LOGIN_CHECK_SECONDS", 0.05)
    app = FastAPI()
    listen.mount_socketio_app(app, login, path="/socket.io")
    app.add_middleware(RequireLogin, login=login)

    def run(test):
        async def main():
            with sockets.socket() as free:
                free.bind(("127.0.0.1", 0))
                port = free.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error", lifespan="off"))
            running = asyncio.create_task(server.serve())
            while not server.started:
                await asyncio.sleep(0.01)

            async def connect(headers, **auth):
                caller = socketio.AsyncClient(reconnection=False)
                caller.got = asyncio.Queue()
                caller.on("*", lambda event, *data: caller.got.put_nowait(event))
                caller.on("disconnect", lambda *reason: caller.got.put_nowait("disconnect"))
                await caller.connect(f"http://127.0.0.1:{port}", headers=headers, auth=auth, transports=["websocket"])
                return caller
            try:
                await asyncio.wait_for(test(connect, listen), 20)
            finally:
                server.should_exit = True
                await running
        asyncio.run(main())
    return run


@pytest.fixture
def headers(client):  # noqa: F811
    return client.session | {"Origin": APP}


def test_the_caller_is_the_person_who_is_logged_in(voice, headers):
    async def test(connect, listen):
        caller = await connect(headers, user_email="bob@example.com", session_id="c1")
        assert await caller.got.get() == "connected"
        assert set(listen._sessions) == {"ann@example.com"}
        call = listen._sessions["ann@example.com"]
        assert call.user.tenant_id == "t1" and call.session_id == "c1"
        await caller.disconnect()
        while listen._sessions:
            await asyncio.sleep(0.01)
    voice(test)


@pytest.mark.parametrize("change", [{"Cookie": "other=1"}, {"Cookie": "itsm_access=abc"}, {"Origin": "https://evil.example.com"}])
def test_nobody_else_can_call(voice, headers, change):
    async def test(connect, listen):
        with pytest.raises(socketio.exceptions.ConnectionError):
            await connect(headers | change, user_email="ann@example.com", session_id="c1")
        assert not listen._sessions
    voice(test)


def test_a_call_ends_with_the_login(voice, headers, records):  # noqa: F811
    async def test(connect, listen):
        caller = await connect(headers, session_id="c1")
        assert await caller.got.get() == "connected"
        await asyncio.sleep(0.3)
        assert caller.connected and caller.got.empty()
        records[1]["ended_at"] = datetime.datetime.now(datetime.timezone.utc)
        assert await caller.got.get() == "disconnect"
        while listen._sessions:
            await asyncio.sleep(0.01)
    voice(test)


def test_a_call_survives_a_short_database_problem(voice, headers, monkeypatch, login):  # noqa: F811
    async def test(connect, listen):
        caller = await connect(headers, session_id="c1")
        assert await caller.got.get() == "connected"
        find_user, failures = login.find_user, []

        async def fail(session_id):
            failures.append(session_id)
            raise ConnectionError("no database")
        monkeypatch.setattr(login, "find_user", fail)
        while len(failures) < 3:
            await asyncio.sleep(0.01)
        assert caller.connected
        monkeypatch.setattr(login, "find_user", find_user)
        await caller.disconnect()
    voice(test)
