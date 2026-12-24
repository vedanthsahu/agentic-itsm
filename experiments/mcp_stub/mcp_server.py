from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any

app = FastAPI(title="MCP Server - Dummy ServiceNow Integration")

# -------------------------------
# 1️⃣ MCP TOOLS REGISTRY
# -------------------------------
TOOLS = [
    {
        "name": "CreateSNOWTicket",
        "description": "Creates a new ServiceNow ticket with the given details.",
        "input_schema": {
            "type": "object",
            "properties": {
                "short_description": {"type": "string"},
                "description": {"type": "string"},
                "priority": {"type": "string"},
            },
            "required": ["short_description", "description"],
        },
    }
]

# In-memory dummy data
INCIDENTS: List[Dict[str, Any]] = []
INCIDENT_COUNTER = 1


# -------------------------------
# 2️⃣ REQUEST SCHEMAS
# -------------------------------
class ToolRequest(BaseModel):
    tool_name: str
    payload: Dict[str, Any]


# -------------------------------
# 3️⃣ ENDPOINTS
# -------------------------------

@app.get("/mcp/tools")
async def list_tools():
    """Return available tools."""
    return {"tools": TOOLS}


@app.post("/mcp/execute")
async def execute_tool(request: ToolRequest):
    """Execute a specific MCP tool."""
    global INCIDENT_COUNTER

    if request.tool_name == "CreateSNOWTicket":
        data = request.payload
        ticket = {
            "number": f"INC{INCIDENT_COUNTER:05}",
            "short_description": data.get("short_description"),
            "description": data.get("description"),
            "priority": data.get("priority", "3 - Moderate"),
            "status": "Open",
        }
        INCIDENTS.append(ticket)
        INCIDENT_COUNTER += 1
        return {"result": "Ticket created successfully", "ticket": ticket}

    raise HTTPException(status_code=404, detail="Tool not found")


@app.get("/mcp/incidents")
async def list_incidents():
    """List all dummy incidents."""
    return {"incidents": INCIDENTS}
