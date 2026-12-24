"""log_execution_time must time async functions, not just the creation of their coroutine."""
import asyncio
import inspect

import pytest

import logger


@pytest.fixture
def records(monkeypatch):
    seen = []
    monkeypatch.setattr(logger.enhanced_logger, "info", lambda msg, extra_data=None: seen.append(extra_data))
    monkeypatch.setattr(logger.enhanced_logger, "exception",
                        lambda msg, exc_info=None, extra_data=None: seen.append(extra_data))
    return seen


def test_async_function_is_timed_until_it_finishes(records):
    @logger.log_execution_time(logger_method="info")
    async def work():
        await asyncio.sleep(0.2)
        return "done"

    assert asyncio.run(work()) == "done"
    assert records[0]["execution_time_seconds"] >= 0.15


def test_async_failure_is_logged_and_raised(records):
    @logger.log_execution_time(logger_method="info")
    async def work():
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        asyncio.run(work())
    assert records[0]["error"] == "boom"


def test_sync_behaviour_and_metadata(records):
    @logger.log_execution_time(logger_method="info")
    def add(a, b):
        "docs"
        return a + b

    assert add(1, b=2) == 3
    assert (add.__name__, add.__doc__) == ("add", "docs")
    assert not inspect.iscoroutinefunction(add)
    assert records[0]["function_name"] == "add"


def test_every_timed_endpoint_is_timed_when_called_through_the_api():
    """the timing decorator must be below the route decorator to have any effect."""
    import ast
    import pathlib
    wrong = []
    for path in (pathlib.Path(__file__).parent.parent / "api").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            names = [ast.unparse(d) for d in getattr(node, "decorator_list", [])]
            if len(names) > 1 and names[0].startswith("log_execution_time"):
                wrong.append(f"{path.name}:{node.name}")
    assert wrong == []


def test_expected_client_errors_are_not_logged_as_failures(monkeypatch):
    """A 403 is a normal answer; an ERROR log could raise an automatic incident."""
    import pytest
    from fastapi import HTTPException
    import logger
    logged = []
    monkeypatch.setattr(logger.enhanced_logger, "exception", lambda *a, **k: logged.append("exception"))

    @logger.log_execution_time()
    def forbidden():
        raise HTTPException(status_code=403)

    with pytest.raises(HTTPException):
        forbidden()
    assert logged == []
