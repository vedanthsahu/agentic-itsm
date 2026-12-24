"""The incident query must stay as it was unless ES_EXACT_MATCH_BOOST is set."""
import services.elastic_incident_service as service

FIELDS = ["Description", "Short Description", "Resolution Notes", "Category", "Subcategory"]
FUZZY = {"multi_match": {"query": "vpn down", "fields": FIELDS, "fuzziness": "AUTO"}}


def test_default_query_is_unchanged(monkeypatch):
    monkeypatch.setattr(service, "ES_EXACT_MATCH_BOOST", 0)
    assert service.build_incident_query("vpn down") == FUZZY


def test_boost_adds_an_exact_clause_and_keeps_the_fuzzy_one(monkeypatch):
    monkeypatch.setattr(service, "ES_EXACT_MATCH_BOOST", 2)
    assert service.build_incident_query("vpn down") == {"bool": {"should": [
        {"multi_match": {"query": "vpn down", "fields": FIELDS, "boost": 2}}, FUZZY]}}
