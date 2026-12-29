"""Which category uploaded files get, and what happens when processing fails. No services needed."""
import types

import pytest
from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from test_person_from_login import ANN
from utils.login import current_user


@pytest.fixture
def upload(monkeypatch):
    import api.upload as api
    import services.embedding_service as embedding
    files, stored = {}, {}

    class Bucket:
        async def upload_from_stream(self, name, stream, metadata):
            file_id = ObjectId()
            files[file_id] = name
            return file_id

        async def delete(self, file_id):
            del files[file_id]

    class Collection:
        async def update_one(self, *args): pass

    async def process(contents, content_type, filename, **kwargs):
        if b"broken" in contents:
            raise ValueError("cannot read file")
        return ["some text"]

    async def store(filename, category, tenant_id, **kwargs):
        assert tenant_id == "t1", "the file must go to the tenant of the person who is logged in"
        stored[filename] = category

    monkeypatch.setattr(api, "get_database", lambda: {"docs.files": Collection()})
    monkeypatch.setattr(api, "get_gridfs_bucket", Bucket)
    monkeypatch.setattr(api, "process_uploaded_file", process)
    monkeypatch.setattr(api, "store_embeddings", store)
    monkeypatch.setattr(embedding, "get_retrieval_model",
                        lambda: types.SimpleNamespace(encode=lambda chunks, **kwargs: [[0.0]] * len(chunks)))
    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[current_user] = lambda: ANN

    def send(names, categories, content=b"text"):
        response = TestClient(app).post(
            "/upload",
            data={"tenant_id": "other", "categories": categories},
            files=[("files", (name, content, "text/plain")) for name in names],
        )
        return response, stored, list(files.values())

    return send


def test_each_file_keeps_its_own_category(upload):
    """the web client sends one field per file; only the last one was read."""
    response, stored, _ = upload(["salaries.txt", "menu.txt"], ["doc_hr", "public"])
    assert response.status_code == 200
    assert stored == {"salaries.txt": "doc_hr", "menu.txt": "public"}


@pytest.mark.parametrize("categories, expected", [
    ("doc_hr,public", {"a.txt": "doc_hr", "b.txt": "public"}),
    ("doc_hr", {"a.txt": "doc_hr", "b.txt": "doc_hr"}),
])
def test_single_field_still_works(upload, categories, expected):
    assert upload(["a.txt", "b.txt"], categories)[1] == expected


def test_default_category_can_be_found_by_search(upload):
    """the client's default is "Public", but searches look for "public"."""
    assert upload(["a.txt"], "Public")[1] == {"a.txt": "public"}


def test_wrong_number_of_categories_is_rejected(upload):
    assert upload(["a.txt", "b.txt", "c.txt"], ["x", "y"])[0].status_code == 400


def test_failed_file_is_not_left_behind(upload):
    """it stayed in the list without being searchable, and could not be uploaded again."""
    response, _, files = upload(["a.txt"], "public", content=b"broken")
    assert response.json()["results"][0]["message"] == "Upload failed"
    assert files == []
