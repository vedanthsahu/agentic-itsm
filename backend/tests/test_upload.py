"""Which category uploaded files get, and what happens to files that cannot be read or stored. No services needed."""
import importlib.util
import io
import sys
import types

import docx
import fitz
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

    def send(names, categories, content=b"text", content_type="text/plain"):
        response = TestClient(app).post(
            "/upload",
            data={"tenant_id": "other", "categories": categories},
            files=[("files", (name, content, content_type)) for name in names],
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


PDF = "application/pdf"
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def pdf(*pages):
    """A page is "text", "scan" (a picture of text) or "blank"."""
    document = fitz.open()
    for kind in pages:
        page = document.new_page()
        if kind == "text":
            page.insert_text((72, 72), "The printer on floor 2 needs a new toner.")
        if kind == "scan":
            with fitz.open(stream=pdf("text"), filetype="pdf") as original:
                page.insert_image(page.rect, stream=original[0].get_pixmap(dpi=100).tobytes("png"))
    return document.tobytes()


def word_file():
    """A Word file without text."""
    file = io.BytesIO()
    docx.Document().save(file)
    return file.getvalue()


def partition_pdf(filename, **options):
    """Stand-in for "unstructured" where it is not installed: one piece of text for the whole file, nothing for pictures."""
    with fitz.open(filename) as document:
        texts = [page.get_text().strip() for page in document]
    if not any(texts):
        return []
    metadata = types.SimpleNamespace(page_number=1, orig_elements=[])
    return [type("CompositeElement", (), {"text": "\n".join(texts), "metadata": metadata})()]


@pytest.fixture
def described(monkeypatch):
    """The real file reader, except for the paid AI model. The list shows which pages the model saw."""
    if importlib.util.find_spec("unstructured") is None:
        monkeypatch.setitem(sys.modules, "unstructured", types.ModuleType("unstructured"))
        monkeypatch.setitem(sys.modules, "unstructured.partition", types.ModuleType("unstructured.partition"))
        monkeypatch.setitem(sys.modules, "unstructured.partition.pdf", types.SimpleNamespace(partition_pdf=partition_pdf))
    import api.upload as api
    import services.multimodal_pdf.processor as processor
    from services.file_processing import process_uploaded_file
    pages = []

    async def describe(page_images):
        pages.extend(page_images)
        return {page: ["a picture"] for page in page_images}

    monkeypatch.setattr(processor, "summarize_images_async", describe)
    # The "upload" fixture has replaced it
    monkeypatch.setattr(api, "process_uploaded_file", process_uploaded_file)
    return pages


@pytest.fixture
def page_data(monkeypatch):
    """What is stored next to the file: page texts, page pictures and search entries."""
    import services.milvus_service as milvus
    import services.page_content_service as content
    import services.page_metadata_service as metadata
    kept = {"texts": set(), "pictures": set(), "search": set()}

    def store(name):
        async def add(file_id, *args): kept[name].add(file_id)
        return add

    def remove(name):
        async def discard(file_id): kept[name].discard(file_id)
        return discard

    monkeypatch.setattr(content, "store_page_texts", store("texts"))
    monkeypatch.setattr(content, "delete_page_texts", remove("texts"), raising=False)
    monkeypatch.setattr(metadata, "store_multiple_page_metadata", store("pictures"))
    monkeypatch.setattr(metadata, "delete_page_metadata", remove("pictures"))
    monkeypatch.setattr(milvus, "delete_embeddings_by_file_id", remove("search"))
    return kept


def test_a_scan_is_refused_with_a_reason(upload, described, page_data):
    """it was answered with "Success", although search could never find it."""
    response, stored, files = upload(["scan.pdf"], "public", pdf("scan", "scan"), PDF)
    result = response.json()["results"][0]
    assert result["message"] == "Upload failed"
    assert "scan" in result["error"] and "selectable text" in result["error"]
    assert (stored, files, described) == ({}, [], []), "nothing is kept, and no AI model is paid for it"


@pytest.mark.parametrize("name, content, content_type", [
    ("empty.txt", b" \n\n ", "text/plain"),
    ("empty.docx", word_file(), WORD),
    ("empty.csv", b"name,room\n", "text/csv"),
], ids=["text", "word", "csv"])
def test_other_files_without_text_are_refused(upload, described, name, content, content_type):
    response, stored, files = upload([name], "public", content, content_type)
    assert response.json()["results"][0]["error"] == "No text was found in this file."
    assert (stored, files) == ({}, [])


def test_scanned_pages_between_normal_pages_are_named(upload, described, page_data):
    response, stored, _ = upload(["mixed.pdf"], "public", pdf("text", "scan", "blank", "scan"), PDF)
    result = response.json()["results"][0]
    assert (result["message"], result["num_chunks"], stored) == ("Success", 1, {"mixed.pdf": "public"})
    assert result["warning"] == "Search cannot find the text on 2 of 4 pages, because they are pictures: 2, 4."


def test_a_readable_file_has_no_warning(upload, described, page_data):
    response, _, files = upload(["guide.pdf"], "public", pdf("text", "blank"), PDF)
    assert "warning" not in response.json()["results"][0]
    assert files == ["guide.pdf"]


def test_a_failed_upload_leaves_no_page_data_behind(upload, described, page_data, monkeypatch):
    """the texts of its pages stayed in the database, and search could still answer from it."""
    import api.upload as api

    async def store_then_fail(file_id, **kwargs):
        page_data["search"].add(file_id)
        assert page_data["texts"] and page_data["pictures"], "the page data is stored before this step"
        raise RuntimeError("connection lost")

    monkeypatch.setattr(api, "store_embeddings", store_then_fail)
    response, _, files = upload(["mixed.pdf"], "public", pdf("text", "scan"), PDF)
    assert response.json()["results"][0]["message"] == "Upload failed"
    assert (page_data, files) == ({"texts": set(), "pictures": set(), "search": set()}, [])


def test_one_failing_cleanup_does_not_stop_the_others(upload, described, page_data, monkeypatch):
    import api.upload as api
    import services.milvus_service as milvus

    async def unavailable(*args, **kwargs):
        raise RuntimeError("search is down")

    monkeypatch.setattr(api, "store_embeddings", unavailable)
    monkeypatch.setattr(milvus, "delete_embeddings_by_file_id", unavailable)
    _, _, files = upload(["mixed.pdf"], "public", pdf("text", "scan"), PDF)
    assert (page_data["texts"], page_data["pictures"], files) == (set(), set(), [])


def test_many_unreadable_pages_are_shortened():
    from api.upload import unreadable_pages_warning
    assert unreadable_pages_warning(list(range(1, 41)), 50).endswith(": 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 and 30 more.")
