from fastapi import FastAPI, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
import asyncio

# Import your application components
from api.ask import router as ask_router
from api.query import router as query_router
from api.ask_snow_live import router as ask_snow_router_live
from api.ask_snow_offline import router as ask_snow_router_offline
from api.confluence_api import router as confluence_router
from api.upload import router as upload_router
from api.knowledge_base import router as knowledge_base_router
from api.files import router as files_router
from api.voice import router as voice_router
from api.chat_history import router as chat_history_router
from api.urlupload import router as web_ingest_router
from api.ask_graph import router as ask_graph_router
from api.configuration import router as configuration_router
from api import tenents
# from api.listen import mount_socketio_app, load_models_async
from api.listen import mount_socketio_app


from api.cloudwatch_insights_api import router as logging_router
from api.cloudwatch_incident_automate_api import router as incident_automate_router
from api.raise_exception_api import router as raise_exception_router
from api.health import router as health_router

from utils.database import connect_to_mongo, close_mongo_connection
from services.embedding_service import get_retrieval_model
from utils.llm_service import get_llm
from utils.confluence import get_confluence_client
from services.reranker_service import get_reranker
from logger import enhanced_logger
from config import config
from api.feedback import router as feedback_router
from services.elastic_incident_service import refresh_incidents

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
import logging

# --- Application Setup ---

# 1. Initialize the FastAPI app
app = FastAPI(title="Agentic ITSM API")

# 2. Add CORS Middleware
allowed_origins = [
    "http://localhost:4200",
    "https://uat.example.com",
    "https://dev.example.com",
    "https://app.example.com",
    "https://app.example.com",
    "https://app.example.com",
    "https://app.example.com",
    "https://cdn.example.com",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"]
)

class SocketIODebugMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Log all requests to socket.io path for debugging
        if "socket.io" in request.url.path:
            enhanced_logger.info(
                f"[HTTP DEBUG] Method: {request.method}, "
                f"Path: {request.url.path}, "
                f"Query: {request.query_params}, "
                f"Headers: {dict(request.headers)}"
            )
        
        try:
            response = await call_next(request)
            if "socket.io" in request.url.path:
                enhanced_logger.info(f"[HTTP DEBUG] Response status: {response.status_code}")
            return response
        except Exception as e:
            enhanced_logger.error(f"[HTTP ERROR] Path: {request.url.path}, Error: {e}",exc_info=True)
            raise

# Add this AFTER the CORS middleware
app.add_middleware(SocketIODebugMiddleware)

# 3. Include all your REST API Routers
app.include_router(ask_router, tags=["RAG"])
app.include_router(query_router, tags=["RAG"])
app.include_router(ask_snow_router_live, tags=["RAG"])
app.include_router(ask_snow_router_offline, tags=["RAG"])
app.include_router(confluence_router, tags=["RAG"])
app.include_router(upload_router, tags=["Knowledge Base"])
app.include_router(knowledge_base_router, tags=["Knowledge Base"])
app.include_router(files_router, tags=["Knowledge Base"])
app.include_router(voice_router, tags=["Voice (Legacy)"])
app.include_router(configuration_router, tags=["configuration"])
# Remove the old listen router
# app.include_router(listen_router, tags=["Voice (Legacy WebSocket)"])
app.include_router(chat_history_router, tags=["Chat History"])
app.include_router(ask_graph_router, tags=["Graph RAG"])
app.include_router(tenents.router, prefix="/org", tags=["Tenants"])
app.include_router(feedback_router, tags=["Feedback"])

app.include_router(web_ingest_router, prefix="/api", tags=["Web Scraper"])

app.include_router(logging_router, tags=["Logging Services"])
app.include_router(incident_automate_router, tags=["Incident Automation"])
app.include_router(raise_exception_router, tags=["Error Simulation"])
app.include_router(health_router, tags=["Health Check"])

# 4. Define Startup and Shutdown Events
@app.on_event("startup")
async def startup_event():
    enhanced_logger.info("Application startup...")
    connect_to_mongo()
    # Runs in the background: a slow ServiceNow or Elasticsearch must not delay start-up
    app.state.incident_refresh = asyncio.create_task(refresh_incidents(config.INCIDENT_REFRESH_MINUTES))
    get_retrieval_model()
    get_llm()
    get_reranker()
    try:
        get_confluence_client()
    except Exception:
        enhanced_logger.warning("Continuing without Confluence.")
    # asyncio.create_task(load_models_async())
    enhanced_logger.info("Application startup complete.")

@app.on_event("shutdown")
async def shutdown_event():
    enhanced_logger.info("Application shutdown...")
    app.state.incident_refresh.cancel()
    close_mongo_connection()
    enhanced_logger.info("Application shutdown complete.")

# 5. Add Health Check and other utility endpoints
@app.get("/", tags=["Health Check"])
async def root():
    return {"message": "Agentic ITSM API is running"}

@app.get("/health", tags=["Health Check"])
async def health_check():
    return {"status": "healthy"}

# 6. Mount the Socket.IO app
mount_socketio_app(app, path="/socket.io")
