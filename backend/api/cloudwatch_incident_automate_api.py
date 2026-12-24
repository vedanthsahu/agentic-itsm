from fastapi import APIRouter, HTTPException
from config import config
from utils.database import get_database
from datetime import datetime, timedelta, timezone
from pymongo import errors
import asyncio
import hashlib
import re
import uuid
import time

from services.snow_create_ticket_service import create_snow_ticket
from logger import enhanced_logger
from cloudwatch_utils.cloudwatch_incident_automate_helper import (create_query, 
                                                       IncidentPayload, 
                                                       LogPayload, fetch_raw_data_for_cloudwatch_incident,
                                                       analyze_retrieval_results,
                                                       get_es_items_new_closed,
                                                       update_snow_incident)


router = APIRouter()


def get_incidents_collection():
    """Lazy initialization of incidents collection."""
    return get_database()["incidents"]


def get_notifications_collection():
    """Lazy initialization of notifications collection."""
    return get_database()["notifications"]


# Parts of a log line that change each time the same error occurs
_VARIABLE_PARTS = re.compile(
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?"  # timestamp
    r"|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}",  # UUID, such as a request ID
    re.IGNORECASE,
)


def _log_fingerprint(log_message: str) -> str:
    normalized = " ".join(_VARIABLE_PARTS.sub("", log_message).split())
    return hashlib.sha256(normalized.encode()).hexdigest()


async def _claim_log(log_message: str) -> bool:
    """
    Reserve this log message. False if it already led to an incident within INCIDENT_DEDUP_HOURS.
    The unique _id makes this safe when the same message arrives twice at the same moment.
    """
    now = datetime.now(timezone.utc)
    expired = now - timedelta(hours=config.INCIDENT_DEDUP_HOURS)
    try:
        await get_database()["incident_log_claims"].update_one(
            {"_id": _log_fingerprint(log_message), "claimed_at": {"$lt": expired}},
            {"$set": {"claimed_at": now}},
            upsert=True,
        )
        return True
    except errors.DuplicateKeyError:
        return False
    except Exception:
        # A possible duplicate is better than a missed incident
        enhanced_logger.warning("Duplicate check failed | Creating the incident without it")
        return True


async def _release_log(log_message: str) -> None:
    """No ticket was created, so the next message like this one must be able to try again."""
    try:
        await get_database()["incident_log_claims"].delete_one({"_id": _log_fingerprint(log_message)})
    except Exception:
        enhanced_logger.warning("Could not release the log message for another attempt")


@router.post("/cloudwatchlogs-incidents")
async def create_incident_cloudwatchlogs(payload: IncidentPayload, log_messages: str):
    if not await _claim_log(log_messages):
        raise HTTPException(status_code=409, detail="Incident already exists")
    try:
        return await _create_incident(payload)
    except Exception:
        await _release_log(log_messages)
        raise


async def _create_incident(payload: IncidentPayload):
    try:
        enhanced_logger.info(
            "Initiating incident creation workflow in ServiceNow based on analyzed findings"
        )

        payload = payload.dict()
        payload["caller_id"] = "Agentic ITSM"

        enhanced_logger.info(
            "Enriching incident details with diagnostic log information"
        )

        enhanced_logger.info(
            "Submitting incident to ServiceNow for creation"
        )
        start_time = time.time()
        snow_response = await asyncio.to_thread(create_snow_ticket, payload)
        elapsed = time.time() - start_time

        if snow_response.get("error"):
            enhanced_logger.error(
                "ServiceNow incident creation failed | Platform returned an error"
            )
            raise HTTPException(status_code=502, detail="ServiceNow ticket creation failed")

        enhanced_logger.info(
            f"ServiceNow incident created successfully in {elapsed:.3f} seconds"
        )


        incident_id = snow_response.get("result", {}).get("number")
        title = snow_response.get("result", {}).get("status")
        now = datetime.now(timezone.utc)
        
        start_time = time.time()
        await asyncio.to_thread(update_snow_incident, incident_id, payload['work_notes'])
        elapsed = time.time() - start_time

        enhanced_logger.info(
            f"ServiceNow incident updated successfully || Work Notes Added. Time Taken: {elapsed:.3f} seconds"
        )

        enhanced_logger.info(
            "Persisting incident record for audit and tracking"
        )

        incident_doc = {
            "_id": str(uuid.uuid4()),
            "incident_id": incident_id,
            "caller_id": "Agentic ITSM",
            "status": "OPEN",
            "source": "CloudWatch Logs",
            "created_at": now,
            "updated_at": now
        }
        incident_doc.update(payload)

        notification_doc = {
            "_id": str(uuid.uuid4()),
            "title": f"New Incident Created - {title}",
            "type_id": incident_id,
            "description": "",
            "type": "INCIDENT",
            "read": False,
            "read_time": now,
            "created_at": now
        }

        # The ticket exists in ServiceNow by now, so a database error must not report a failure
        try:
            await get_incidents_collection().insert_one(incident_doc)
            await get_notifications_collection().insert_one(notification_doc)
            enhanced_logger.info("Incident and its notification stored")
        except Exception:
            enhanced_logger.error(
                f"Incident {incident_id} was created in ServiceNow but not stored in MongoDB",
                exc_info=True
            )

        return {
            "message": "Incident created successfully",
            "incident_id": incident_id
        }

    except HTTPException:
        raise

    except Exception as e:
        enhanced_logger.error(
            "Incident creation failed | Unexpected error occurred",
            exc_info=True
        )
        raise HTTPException(
            status_code=500,
            detail="Incident creation failed"
        )

      
# ---------------- API ----------------
@router.post("/cloudwatchlogs-ingest")
async def ingest_log(payload: LogPayload):

    if not payload.message.strip():
        enhanced_logger.error(
            "Log ingestion failed | Incoming log message is empty"
        )
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    if not await _claim_log(payload.message):
        enhanced_logger.info("Log message skipped | An incident was already created for it")
        return {
            "res": "done",
            "status": "duplicate",
            "message": "An incident was already created for this log message."
        }
    try:
        return await _create_incident_from_log(payload.message)
    except Exception:
        await _release_log(payload.message)
        raise


async def _create_incident_from_log(cloudwatch_logs: str):
    enhanced_logger.info(
        "CloudWatch Error log received | Starting incident intelligence workflow"
    )

    enhanced_logger.info(
        "Interpreting log content to identify the core issue"
    )
    effective_query = await asyncio.to_thread(create_query, cloudwatch_logs)

    enhanced_logger.info(
        "Search context generated | Initiating discovery across ServiceNow, Confluence, and Knowledge Base"
    )

    # print("effective query---", effective_query)

    resultant_docs = await fetch_raw_data_for_cloudwatch_incident(effective_query)

    es_items = resultant_docs.get("es_items", [])
    new_items, closed_items = get_es_items_new_closed(es_items)
    # print("new items ==============",new_items)
    # print("closed items",closed_items)
    confluence_docs = resultant_docs.get("confluence_docs", [])
    knowledgebase_info = resultant_docs.get("knowledgebase_info", [])

    # print("confluence_docs----",confluence_docs)
    # print("==============================================")
    # print("knowledgebase_info-----",knowledgebase_info)

    try:
        enhanced_logger.info(
            "Evaluating retrieved information to determine incident details"
        )
        start_time = time.time()
        incident_payload = await asyncio.to_thread(
            analyze_retrieval_results,
            cloudwatch_logs,
            new_items[:5],
            confluence_docs,
            knowledgebase_info,
            closed_items[:3]
        )
        elapsed = time.time() - start_time
        # print("Payload ",incident_payload)
        incident_payload['work_notes'] = (
                incident_payload["work_notes"]
                + "\n\nHere are the exact log messages:\n"
                + cloudwatch_logs
                + "\n\n" + incident_payload['close_notes']
            )

        enhanced_logger.info(
            f"Incident analysis completed | Recommended incident details prepared in {elapsed:.3f} seconds"
        )
    except Exception:
        enhanced_logger.error(
            "Incident analysis failed | Unable to determine incident details",
            exc_info=True
        )
        raise HTTPException(
            status_code=500,
            detail="Incident analysis failed"
        )
    # print("Payload ",incident_payload)
    
    await _create_incident(IncidentPayload(**incident_payload))

    enhanced_logger.info(
        "CloudWatch log processing completed | Incident workflow executed successfully"
    )

    return {
        "res": "done",
        "status": "logged",
        "message": "Error log processed successfully and incident created in ServiceNow."
    }
