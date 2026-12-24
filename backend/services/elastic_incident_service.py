#eS
# services/elastic_incident_service.py
import os
from elasticsearch import Elasticsearch
from elasticsearch.exceptions import ConnectionError, NotFoundError, RequestError
from services.snow_fetch_closed_incidents_service import get_closed_incidents
from logger import enhanced_logger

ES_HOST = os.getenv("ES_HOST", "http://localhost:9200")
ES_INDEX = os.getenv("ES_INDEX", "snow_incidents")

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


def search_incidents(keyword: str):
    """Search incidents using keyword across multiple fields."""
    if not check_connection():
        return {"error": "Elasticsearch connection failed"}

    try:
        if not es.indices.exists(index=ES_INDEX):
            return {"error": f"Index '{ES_INDEX}' does not exist. Run indexing first."}

        query = {
            "multi_match": {
                "query": keyword,
                "fields": [
                    "Description",
                    "Short Description",
                    "Resolution Notes",
                    "Category",
                    "Subcategory",
                ],
                "fuzziness": "AUTO"
            }
        }

        res = es.search(index=ES_INDEX, query=query, size=10)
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
