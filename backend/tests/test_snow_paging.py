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


def _ask(monkeypatch, text, cached, offset, found=()):
    """Run the real retrieval step with a cached result list and a fake search."""
    import asyncio
    import services.rag_snow_service_live as live
    searches = []

    async def card(incident): return incident["Number"]
    async def keywords(query): return query
    def search(keyword):
        searches.append(keyword)
        return found if isinstance(found, dict) else list(found)

    monkeypatch.setattr(live, "humanize_incident_card", card)
    monkeypatch.setattr(live, "extract_keywords", keywords)
    monkeypatch.setattr(live, "search_incidents", search)
    monkeypatch.setattr(live, "get_closed_incidents", lambda keyword: {"result": {"cases": []}})
    state = {"original_question": text, "cached_results": cached, "results_offset": offset, "last_query": "vpn"}
    return asyncio.run(live.generate_info_retrieval_node(state)), searches


def test_show_more_after_the_last_page_does_not_start_again(monkeypatch):
    """Regression test for a fixed bug."""
    cached = [{"Number": f"INC{i}"} for i in range(3)]
    result, searches = _ask(monkeypatch, "show more", cached, offset=3, found=cached)
    assert searches == []
    assert "No more" in result["generation"]
    assert "INC0" not in result["generation"].split("<!--")[0]


def test_unknown_incident_number_falls_back_to_search(monkeypatch):
    """Existing behaviour that the paging fix must keep."""
    result, searches = _ask(monkeypatch, "INC0012345", [], offset=0, found=[{"Number": "INC0012345"}])
    assert searches == ["INC0012345"]
    assert "INC0012345" in result["generation"]


def test_search_before_the_first_import_says_so(monkeypatch):
    """Right after the first start there is no incident index yet."""
    from services.elastic_incident_service import INDEX_MISSING
    result, _ = _ask(monkeypatch, "vpn drops", [], offset=0, found={"error": INDEX_MISSING})
    assert "not been imported yet" in result["generation"]


def test_other_search_errors_keep_the_general_message(monkeypatch):
    result, _ = _ask(monkeypatch, "vpn drops", [], offset=0, found={"error": "connection refused"})
    assert "Failed to retrieve incident data." in result["generation"]
