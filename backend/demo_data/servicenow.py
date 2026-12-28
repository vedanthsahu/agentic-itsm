"""A stand-in for the ServiceNow endpoints the app calls, filled with made-up incidents.

Changes are kept in memory and are gone after a restart. For development only.
"""
from __future__ import annotations

import hmac
import json
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, ConfigDict

from demo_data.generator import generate, random_incidents


class NewIncident(BaseModel):
    model_config = ConfigDict(extra="allow")  # the app sends more fields than the demo keeps
    short_description: str
    description: str = ""
    category: str = ""
    subcategory: str = ""
    work_notes: str = ""


class IncidentUpdate(BaseModel):
    incident_number: str
    work_notes: str


def create_app(seed: int = 1, username: str = "demo", password: str = "demo") -> FastAPI:
    basic = HTTPBasic()

    def check_login(given: HTTPBasicCredentials = Depends(basic)) -> None:
        same = [hmac.compare_digest(a.encode(), b.encode())
                for a, b in ((given.username, username), (given.password, password))]
        if not all(same):
            raise HTTPException(401, "Wrong user name or password")

    app = FastAPI(title="Demo ServiceNow", dependencies=[Depends(check_login)])
    incidents = {i["Number"]: i for i in generate(seed).incidents}

    # The handlers are async and never wait, so two requests cannot get the same number.
    @app.get("/api/x_itsm/agentic_itsm_incident_create/query")
    async def query(keyword: str = "") -> dict:
        words = keyword.lower().split()
        found = [i for i in incidents.values() if all(w in json.dumps(i, ensure_ascii=False).lower() for w in words)]
        return {"result": {"cases": found}}

    @app.post("/api/x_itsm/agentic_itsm_incident_create")
    async def create(new: NewIncident) -> dict:
        number = f"INC{max(int(n[3:]) for n in incidents) + 1:07d}"
        incidents[number] = {
            "Number": number, "Short Description": new.short_description, "Description": new.description,
            "Resolution Notes": "", "Category": new.category, "Subcategory": new.subcategory,
            "State": "New", "Work Notes": new.work_notes}
        return {"result": {"number": number, "status": "created"}}

    @app.post("/api/x_itsm/agentic_itsm_ai_agent/incident_update")
    async def update(change: IncidentUpdate) -> dict:
        incident = incidents.get(change.incident_number)
        if incident is None:
            raise HTTPException(404, "Incident not found")
        incident["Work Notes"] = "\n".join(filter(None, [incident.get("Work Notes"), change.work_notes]))
        return {"result": {"number": change.incident_number, "status": "updated"}}

    @app.get("/demo/incidents")
    async def more(count: int = Query(10, ge=1, le=1000), seed: Optional[int] = None) -> List[dict]:
        """Further random incidents. They are only returned, not stored."""
        return random_incidents(count, seed)

    return app
