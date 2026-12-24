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
