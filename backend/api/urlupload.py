"""
FastAPI Endpoint: URL → Scrape → GraphRAG Indexing → Neo4j Update
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.graphrag_pipeline import process_url_and_update_graph

router = APIRouter()

class URLRequest(BaseModel):
    url: str


@router.post("/update_graph")
def update_graph_from_url(request: URLRequest):
    """
    POST /api/update_graph
    Example Body:
    {
        "url": "https://example.com/articles"
    }
    """
    try:
        result = process_url_and_update_graph(request.url.strip())
        return result
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
