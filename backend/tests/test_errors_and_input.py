"""What users see when something goes wrong, and what the API refuses."""
import logging

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.feedback import FeedbackRequest
from api.raise_exception_api import add_error_simulation
from models.question_request import QuestionRequest
from utils.errors import add_error_handlers


@pytest.fixture
def client():
    app = FastAPI()
    add_error_handlers(app)

    @app.get("/raw")
    def raw():
        raise HTTPException(status_code=500, detail="Failed: mongodb://db.internal:27017 refused")

    @app.get("/crash")
    def crash():
        raise RuntimeError("mongodb://db.internal:27017 refused")

    @app.get("/missing")
    def missing():
        raise HTTPException(status_code=404, detail="File not found")

    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize("path", ["/raw", "/crash"])
def test_details_go_to_the_log_and_the_user_gets_a_reference(client, path, monkeypatch):
    from utils import errors
    logged = []
    monkeypatch.setattr(errors.enhanced_logger, "error", lambda message, **kw: logged.append(message))
    response = client.get(path)
    body = response.json()
    assert response.status_code == 500
    assert "db.internal" not in response.text
    assert body["reference"] in body["detail"] and body["detail"] == body["message"]
    assert body["reference"] in logged[0] and "db.internal" in logged[0]


def test_expected_errors_keep_their_message(client):
    response = client.get("/missing")
    assert response.status_code == 404
    assert response.json()["detail"] == response.json()["message"] == "File not found"


@pytest.mark.parametrize("app_env, status", [(None, 404), ("production", 404), ("development", 409)])
def test_errors_can_only_be_simulated_in_development(monkeypatch, app_env, status):
    monkeypatch.delenv("APP_ENV", raising=False)
    if app_env:
        monkeypatch.setenv("APP_ENV", app_env)
    app = FastAPI()
    add_error_simulation(app)
    body = {"error_type": "Generic_Error", "error_subtype": "PASSWORD_ROTATION_FAILED"}
    assert TestClient(app).post("/cause-error", json=body).status_code == status


@pytest.mark.parametrize("model, valid", [
    (QuestionRequest, {"question": "q"}),
    (FeedbackRequest, {"promptId": "p", "model_enum": "ask", "session_id": "s"}),
])
def test_unknown_fields_are_refused(model, valid):
    model(**valid)
    with pytest.raises(ValidationError):
        model(**valid, tenant_id="other")
    with pytest.raises(ValidationError):
        model(**valid, user_email="other@example.com")


def test_a_failed_upload_still_explains_what_the_user_did_wrong():
    from utils.errors import log_with_reference
    assert log_with_reference("Upload", HTTPException(400, "Unsupported file type: a.exe")) == "Unsupported file type: a.exe"
    assert "db.internal" not in log_with_reference("Upload", RuntimeError("db.internal"))
