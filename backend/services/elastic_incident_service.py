#eS
# services/elastic_incident_service.py
import asyncio
import os
from elasticsearch import Elasticsearch
from elasticsearch.exceptions import ConnectionError, NotFoundError, RequestError
from services.snow_fetch_closed_incidents_service import get_closed_incidents
from logger import enhanced_logger

ES_HOST = os.getenv("ES_HOST", "http://localhost:9200")
ES_INDEX = os.getenv("ES_INDEX", "snow_incidents")
INDEX_MISSING = f"Index '{ES_INDEX}' does not exist. Run indexing first."

# Extra weight for exactly matching words. 0 keeps the original query, where a near-miss
# spelling counts as much as the exact word. 2 gave better ranking on public benchmarks;
# see docs/engineering/RETRIEVAL_EVALUATION.md before enabling it.
ES_EXACT_MATCH_BOOST = float(os.getenv("ES_EXACT_MATCH_BOOST") or 0)

# Initialize ES client
es = Elasticsearch(ES_HOST, verify_certs=False)


def check_connection() -> bool:
    """Verify Elasticsearch availability with detailed diagnostics."""
    try:
        enhanced_logger.info(f"Checking Elasticsearch at {ES_HOST}")
        info = es.info()
        enhanced_logger.info(
            f"Connected to Elasticsearch cluster '{info['cluster_name']}' "
            f"(node: {info['name']}, version: {info['version']['number']})"
        )
        return True

    except Exception as e:
        enhanced_logger.error(
            f"❌ Elasticsearch connection failed.\n"
            f"Host: {ES_HOST}\n"
            f"Type: {type(e).__name__}\n"
            f"Details: {str(e)}",
            exc_info=True
        )
        return False


def index_incidents() -> dict:
    """Fetch from ServiceNow API and index in Elasticsearch."""
    if not check_connection():
        return {"error": "Elasticsearch connection failed"}

    try:
        data = get_closed_incidents()
        if "error" in data:
            return {"error": data["error"]}

        result = data.get("result", {})
        cases = result.get("cases", [])
        if not cases:
            return {"status": "no_data"}

        # Create index if missing
        if not es.indices.exists(index=ES_INDEX):
            es.indices.create(index=ES_INDEX, ignore=400)

        for case in cases:
            doc_id = case.get("Number") or case.get("number")
            if not doc_id:
                continue
            es.index(index=ES_INDEX, id=doc_id, document=case)

        enhanced_logger.info(f"Indexed {len(cases)} incidents into {ES_INDEX}")
        return {"status": "indexed", "count": len(cases)}

    except RequestError as re:
        return {"error": f"Invalid request: {re}"}
    except ConnectionError as ce:
        return {"error": f"Elasticsearch connection failed: {ce}"}
    except Exception as e:
        return {"error": str(e)}


async def refresh_incidents(interval_minutes: float) -> None:
    """Index incidents now and then every `interval_minutes`; 0 means only once. Never raises."""
    while True:
        try:
            result = await asyncio.to_thread(index_incidents)
            if isinstance(result, dict) and "error" in result:
                enhanced_logger.warning(f"Incidents were not indexed: {result['error']}")
        except Exception as e:
            enhanced_logger.warning(f"Incidents were not indexed: {e}")
        if interval_minutes <= 0:
            return
        await asyncio.sleep(interval_minutes * 60)


def build_incident_query(keyword: str) -> dict:
    """Elasticsearch query over the incident fields; tolerates misspelt words."""
    exact = {
        "query": keyword,
        "fields": [
            "Description",
            "Short Description",
            "Resolution Notes",
            "Category",
            "Subcategory",
        ],
    }
    fuzzy = {"multi_match": {**exact, "fuzziness": "AUTO"}}
    if ES_EXACT_MATCH_BOOST <= 0:
        return fuzzy
    return {"bool": {"should": [{"multi_match": {**exact, "boost": ES_EXACT_MATCH_BOOST}}, fuzzy]}}


def search_incidents(keyword: str):
    """Search incidents using keyword across multiple fields."""
    if not check_connection():
        return {"error": "Elasticsearch connection failed"}

    try:
        if not es.indices.exists(index=ES_INDEX):
            return {"error": INDEX_MISSING}

        res = es.search(index=ES_INDEX, query=build_incident_query(keyword), size=10)
        hits = res["hits"]["hits"]

        if not hits:
            return {"status": "no_results", "keyword": keyword}

        return [hit["_source"] for hit in hits]

    except NotFoundError:
        return {"error": f"Index '{ES_INDEX}' not found."}
    except ConnectionError as ce:
        return {"error": f"Elasticsearch connection failed: {ce}"}
    except Exception as e:
        return {"error": str(e)}
