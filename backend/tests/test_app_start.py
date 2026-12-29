"""The whole API must load when optional services are not configured, and must be closed to visitors without a login."""
import json
import os
import pathlib
import subprocess
import sys

import pytest

from test_login import PUBLIC_KEY

# Asks for every route without a login, and prints which ones answer
CODE = """
import json, re, main
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
client = TestClient(main.app, raise_server_exceptions=False)

def refuses_sockets(path):
    try:
        with client.websocket_connect(path, headers={"Origin": "http://localhost:4200"}):
            return False
    except WebSocketDisconnect:
        return True

routes, answered = [], []
for route in main.app.routes:
    path = re.sub("{.*?}", "x", route.path)
    routes.append(route.path)
    for method in getattr(route, "methods", None) or ["GET", "POST"]:
        if client.request(method, path).status_code != 401:
            answered.append(route.path)
    if not refuses_sockets(path + ("/?EIO=4&transport=websocket" if "socket.io" in path else "")):
        answered.append("socket " + route.path)
print("RESULT", json.dumps([routes, answered]))
"""


@pytest.fixture(scope="module")
def started(tmp_path_factory):
    """an AWS client was created while loading the code, so an AWS problem stopped the whole API."""
    tmp_path = tmp_path_factory.mktemp("aws")
    pytest.importorskip("atlassian")
    # A client cannot be created from this profile, because it refers to one that does not exist.
    aws_config = tmp_path / "config"
    aws_config.write_text("[default]\nrole_arn = arn:aws:iam::123456789012:role/x\nsource_profile = missing\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("AWS_")}
    env |= {"AWS_CONFIG_FILE": str(aws_config), "AWS_SHARED_CREDENTIALS_FILE": str(tmp_path / "none"),
            "OPENAI_API_KEY": "not-a-key", "PYTHONIOENCODING": "utf-8",
            "LOGIN_PUBLIC_KEY": PUBLIC_KEY, "APP_URL": "", "LOG_INGEST_KEY": ""}
    result = subprocess.run([sys.executable, "-c", CODE], env=env, capture_output=True, text=True, encoding="utf-8",
                            cwd=pathlib.Path(__file__).parent.parent, timeout=600)
    assert result.returncode == 0, result.stderr[-2000:]
    return json.loads(result.stdout.split("RESULT ")[1].splitlines()[0])


def test_app_loads_without_usable_aws_credentials(started):
    assert {"/ask", "/query", "/asksnowlive", "/asksnowoffline", "/upload", "/health/ready", "/socket.io"} <= set(started[0])


def test_only_the_health_checks_answer_without_a_login(started):
    assert set(started[1]) == {"/", "/health", "/health/ready"}
