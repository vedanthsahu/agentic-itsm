"""ordinary questions must not be mistaken for a "show more" request."""
import pytest

from services.rag_snow_service_live import _wants_more


@pytest.mark.parametrize("text", [
    "more", "Next", "continue", "show more", "see more", "show me more incidents", "next page please",
    "Can I see some more tickets?", "yes, show me the next ones",
])
def test_paging_requests(text):
    assert _wants_more(text)


@pytest.mark.parametrize("text", [
    "I can't log in anymore", "nextcloud is down", "need more memory on the server", "vpn", "", None,
    "tell me more about the vpn outage", "laptop will not continue booting",
])
def test_new_questions(text):
    assert not _wants_more(text)
