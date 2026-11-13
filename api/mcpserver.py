# api/mcp_server.py
import os
import typing as t
from fastapi import FastAPI, HTTPException, status, Body
from pydantic import BaseModel, Field
import httpx
from logger import enhanced_logger
from config import (
    SNOW_INSTANCE,
    SNOW_USERNAME,
    SNOW_PASSWORD,
    SNOW_BEARER_TOKEN,
    MCP_SERVER_HOST,
    MCP_SERVER_PORT,
)

app = FastAPI(title="MCP Server - ServiceNow Bridge", version="1.0")

# ---------- Pydantic models for requests/responses ----------

class IncidentCreateRequest(BaseModel):
    short_description: str = Field(..., example="User cannot login to VPN")
    description: t.Optional[str] = Field("", example="Detailed description of the issue")
    category: t.Optional[str] = Field(None, example="network")
    subcategory: t.Optional[str] = Field(None, example="vpn")
    priority: t.Optional[int] = Field(3, example=3)
    caller_id: t.Optional[str] = Field(None, example="john.doe@example.com")
    additional_fields: t.Optional[dict] = Field(None, example={"u_custom_field": "value"})


class IncidentUpdateRequest(BaseModel):
    short_description: t.Optional[str] = None
    description: t.Optional[str] = None
    priority: t.Optional[int] = None
    state: t.Optional[int] = None
    additional_fields: t.Optional[dict] = None


class IncidentSearchRequest(BaseModel):
    query: t.Optional[str] = Field(None, example="active=true^caller_id=john.doe@example.com")
    limit: int = Field(25, example=25)
    offset: int = Field(0, example=0)


class IncidentResponse(BaseModel):
    sys_id: str
    number: t.Optional[str] = None
    short_description: t.Optional[str] = None
    description: t.Optional[str] = None
    state: t.Optional[int] = None
    priority: t.Optional[int] = None
    raw: dict = Field({}, description="Full raw response from ServiceNow")


# ---------- Helper: build auth headers / base client ----------

def _get_auth_headers():
    """Return (headers, auth) where headers is dict and auth is tuple or None"""
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if SNOW_BEARER_TOKEN:
        headers["Authorization"] = f"Bearer {SNOW_BEARER_TOKEN}"
        return headers, None
    # else Basic Auth will be used via httpx auth param
    return headers, (SNOW_USERNAME, SNOW_PASSWORD)


def _snow_api_url(path: str) -> str:
    """
    path: e.g. '/api/now/table/incident' or '/api/now/table/incident/{sys_id}'
    SNOW_INSTANCE must include protocol and domain, e.g. https://dev12345.service-now.com
    """
    base = SNOW_INSTANCE.rstrip("/")
    if not base:
        raise RuntimeError("SNOW_INSTANCE is not configured in config.py / environment")
    return f"{base}{path}"


# ---------- Async HTTP client factory ----------

async def _get_http_client():
    headers, auth = _get_auth_headers()
    client = httpx.AsyncClient(timeout=30.0, headers=headers)
    if auth:
        client.auth = auth
    return client


# ---------- Endpoints: create, get, search, update, close incident ----------

@app.post("/mcp/create_incident", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED)
async def create_incident(payload: IncidentCreateRequest):
    """
    Create an incident in ServiceNow.
    """
    try:
        client = await _get_http_client()
        payload_dict = payload.dict(exclude_none=True)
        # ServiceNow expects fields directly on body or via "fields" - with table API we send body with fields
        url = _snow_api_url("/api/now/table/incident")
        enhanced_logger.info("MCP: Creating incident in SNOW", extra={"payload": payload_dict})
        r = await client.post(url, json=payload_dict)
        await client.aclose()

        if r.status_code not in (200, 201):
            enhanced_logger.error("SNOW create incident failed", extra={"status": r.status_code, "text": r.text})
            raise HTTPException(status_code=502, detail=f"ServiceNow returned {r.status_code}: {r.text}")

        body = r.json()
        result = body.get("result", {})
        return IncidentResponse(
            sys_id=result.get("sys_id"),
            number=result.get("number"),
            short_description=result.get("short_description"),
            description=result.get("description"),
            state=result.get("state"),
            priority=result.get("priority"),
            raw=result
        )
    except RuntimeError as re:
        enhanced_logger.exception("MCP create incident config error", exc_info=re)
        raise HTTPException(status_code=500, detail=str(re))
    except Exception as e:
        enhanced_logger.exception("MCP create incident unexpected error", exc_info=e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/mcp/get_incident/{sys_id}", response_model=IncidentResponse)
async def get_incident(sys_id: str):
    """
    Get a single incident by sys_id.
    """
    try:
        client = await _get_http_client()
        url = _snow_api_url(f"/api/now/table/incident/{sys_id}")
        r = await client.get(url)
        await client.aclose()

        if r.status_code != 200:
            enhanced_logger.error("SNOW get incident failed", extra={"status": r.status_code, "text": r.text})
            raise HTTPException(status_code=502, detail=f"ServiceNow returned {r.status_code}: {r.text}")

        body = r.json()
        result = body.get("result", {})
        return IncidentResponse(
            sys_id=result.get("sys_id"),
            number=result.get("number"),
            short_description=result.get("short_description"),
            description=result.get("description"),
            state=result.get("state"),
            priority=result.get("priority"),
            raw=result
        )
    except Exception as e:
        enhanced_logger.exception("MCP get incident unexpected error", exc_info=e)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/mcp/search_incidents", response_model=dict)
async def search_incidents(query: IncidentSearchRequest = Body(...)):
    """
    Search incidents. Query uses ServiceNow encoded query language (e.g. "active=true^priority=1").
    Response includes 'results' list and paging info.
    """
    try:
        client = await _get_http_client()
        url = _snow_api_url("/api/now/table/incident")
        params = {
            "sysparm_query": query.query or "",
            "sysparm_limit": query.limit,
            "sysparm_offset": query.offset,
        }
        r = await client.get(url, params=params)
        await client.aclose()

        if r.status_code != 200:
            enhanced_logger.error("SNOW search incidents failed", extra={"status": r.status_code, "text": r.text})
            raise HTTPException(status_code=502, detail=f"ServiceNow returned {r.status_code}: {r.text}")

        body = r.json()
        results = body.get("result", [])
        # Minimal postprocessing: pick selected fields per result to keep payload smaller
        simplified = []
        for res in results:
            simplified.append({
                "sys_id": res.get("sys_id"),
                "number": res.get("number"),
                "short_description": res.get("short_description"),
                "state": res.get("state"),
                "priority": res.get("priority"),
                "raw": res
            })
        return {"count": len(simplified), "results": simplified}
    except Exception as e:
        enhanced_logger.exception("MCP search incidents unexpected error", exc_info=e)
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/mcp/update_incident/{sys_id}", response_model=IncidentResponse)
async def update_incident(sys_id: str, payload: IncidentUpdateRequest):
    """
    Update given fields on an incident. Returns the updated incident.
    """
    try:
        client = await _get_http_client()
        url = _snow_api_url(f"/api/now/table/incident/{sys_id}")
        payload_dict = payload.dict(exclude_none=True)
        # merge additional_fields if provided
        additional = payload_dict.pop("additional_fields", None)
        if additional:
            payload_dict.update(additional)

        r = await client.patch(url, json=payload_dict)
        await client.aclose()

        if r.status_code not in (200, 201):
            enhanced_logger.error("SNOW update incident failed", extra={"status": r.status_code, "text": r.text})
            raise HTTPException(status_code=502, detail=f"ServiceNow returned {r.status_code}: {r.text}")

        body = r.json()
        result = body.get("result", {})
        return IncidentResponse(
            sys_id=result.get("sys_id"),
            number=result.get("number"),
            short_description=result.get("short_description"),
            description=result.get("description"),
            state=result.get("state"),
            priority=result.get("priority"),
            raw=result
        )
    except Exception as e:
        enhanced_logger.exception("MCP update incident unexpected error", exc_info=e)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/mcp/close_incident/{sys_id}", response_model=IncidentResponse)
async def close_incident(sys_id: str, resolution: t.Optional[str] = Body("", embed=True)):
    """
    Close / resolve an incident. We'll set state and add close notes. Adjust to your SNOW workflow.
    - Common SNOW states: 6 = Resolved, 7 = Closed (depends on instance)
    """
    try:
        client = await _get_http_client()
        url = _snow_api_url(f"/api/now/table/incident/{sys_id}")
        # We set a typical 'state' value for Resolved + resolution notes; adjust if your instance uses different states.
        payload = {"state": 6}
        if resolution:
            payload["close_notes"] = resolution
            payload["close_code"] = "Closed/Resolved by MCP"  # optional; adjust per your instance
        r = await client.patch(url, json=payload)
        await client.aclose()

        if r.status_code not in (200, 201):
            enhanced_logger.error("SNOW close incident failed", extra={"status": r.status_code, "text": r.text})
            raise HTTPException(status_code=502, detail=f"ServiceNow returned {r.status_code}: {r.text}")

        body = r.json()
        result = body.get("result", {})
        return IncidentResponse(
            sys_id=result.get("sys_id"),
            number=result.get("number"),
            short_description=result.get("short_description"),
            description=result.get("description"),
            state=result.get("state"),
            priority=result.get("priority"),
            raw=result
        )

    except Exception as e:
        enhanced_logger.exception("MCP close incident unexpected error", exc_info=e)
        raise HTTPException(status_code=500, detail=str(e))


# ---------- Health check / readiness ----------

@app.get("/mcp/health", response_model=dict)
async def health():
    return {"status": "ok", "service": "mcp_snow_bridge"}
