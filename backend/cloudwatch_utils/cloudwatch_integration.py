from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict, Tuple, Literal
from datetime import datetime, timedelta, timezone
import boto3
import time
import os
import json
from enum import Enum
from logger import enhanced_logger
from urllib.parse import quote
from cloudwatch_utils.prompt_template import (analyze_cloudwatch_logs_prompt_template, 
                                              cloudwatch_query_classification_prompt,
                                              cloudwatch_greeting_prompt,
                                              cloudwatch_extract_searchterms_prompt)

from dotenv import load_dotenv
load_dotenv()

# Initialize CloudWatch Logs client
# Configure AWS credentials via environment variables or AWS config
_logs_client = None


def get_logs_client():
    """Created on first use, so that missing AWS credentials do not stop the whole API from starting."""
    global _logs_client
    if _logs_client is None:
        _logs_client = boto3.client('logs', region_name='ap-south-1')  # Update region as needed
    return _logs_client

class TimeRange(str, Enum):
    LAST_15_MIN = "15m"
    LAST_30_MIN = "30m"
    LAST_1_HOUR = "1h"
    LAST_6_HOURS = "6h"
    LAST_24_HOURS = "24h"
    LAST_7_DAYS = "7d"
    CUSTOM = "custom"

class CloudWatchLogQueryRequest(BaseModel):
    query: str = Field(..., description="User query (e.g., '404 error', 'timeout issues')")
    log_group_name: List[str] = Field(..., description="CloudWatch log group name")
    time_range: TimeRange = Field(default=TimeRange.LAST_1_HOUR, description="Time range for logs")
    start_time: Optional[datetime] = Field(None, description="Custom start time (ISO format)")
    end_time: Optional[datetime] = Field(None, description="Custom end time (ISO format)")
    limit: int = Field(default=100, ge=1, le=10000, description="Maximum number of log entries")
    
    @validator('start_time', 'end_time', pre=True)
    def _parse_datetime(cls, v):
        """Accept datetimes or parse common string formats into datetime."""
        if v is None:
            return None
        if isinstance(v, datetime):
            return v
        if isinstance(v, str):
            s = v.strip()
            # Try ISO format first
            try:
                return datetime.fromisoformat(s)
            except Exception:
                pass
            # Try dateutil if available for flexible parsing
            try:
                from dateutil.parser import parse as dateparse
                return dateparse(s)
            except Exception:
                pass
            # Fallback to common formats
            fmts = [
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M",
                "%Y-%m-%d",
                "%m/%d/%Y %H:%M:%S",
                "%m/%d/%Y %H:%M",
                "%m/%d/%Y",
            ]
            for fmt in fmts:
                try:
                    return datetime.strptime(s, fmt)
                except Exception:
                    pass
        raise ValueError(f"Invalid datetime format for value: {v}")

    class Config:
        json_schema_extra = {
            "example": {
                "query": "I am getting 404 error",
                "log_group_name": "/aws/lambda/my-function",
                "time_range": "1h",
                "limit": 50
            }
        }

class QueryAnalysis(BaseModel):
    error_identifiers: List[str]
    context_keywords: List[str]
    errorCode : str

class CloudwatchLogsAnalysis(BaseModel):
    summary: str
    where_issue_occurred: str
    next_steps: List[str]

class CloudWatchLogEntry(BaseModel):
    timestamp: str
    message: str
    log_stream: str


# class CloudWatchLogQueryResponse(BaseModel):
#     query: str
#     log_group: str
#     analyzed_response: CloudwatchLogsAnalysis
#     total_logs: int
#     time_range: Dict[str, str]
#     logs: List[CloudWatchLogEntry]
#     query_id: str
#     execution_time_ms: int

class CloudWatchPerLogGroupResult(BaseModel):
    log_group: str
    query_id: str
    total_logs: int
    logs: List[CloudWatchLogEntry]
    error: Optional[str] = None

class CloudWatchLogQueryResponse(BaseModel):
    query: str
    log_groups: List[str]                       # 👈 multiple log groups
    analyzed_response: CloudwatchLogsAnalysis   # 👈 combined analysis
    total_logs: int                             # 👈 total across all groups
    time_range: Dict[str, str]
    source : List[Dict]
    logs: List[CloudWatchPerLogGroupResult]  # 👈 per log group
    execution_time_ms: int


class ErrorDetail(BaseModel):
    error: str
    detail: str

class QueryClassifier(BaseModel):
    """Classify the user's question into one of three categories."""
    query_type: Literal["greeting", "troubleshooting"] = Field(
        description="The category of the user's query."
    )


def classify_query(user_query: str) -> str:
    
    prompt = cloudwatch_query_classification_prompt.format(user_query=user_query)
    # print("Classification Prompt:", prompt)
    try:
        from openai import OpenAI
        client = OpenAI()
        response = client.chat.completions.parse(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a query classifier for an AI assistant."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.01,
            response_format=QueryClassifier
        )
        # print("Classification response:", response)
        return response.choices[0].message.parsed.query_type
    except Exception as e:
        enhanced_logger.error(f"Error classifying query: {e}",exc_info=True)
        return "troubleshooting"  # Default to troubleshooting on error


def greeting_user_query(user_query: str) -> str:
    
    prompt = cloudwatch_greeting_prompt.format(user_query=user_query)
    try:
        from openai import OpenAI
        client = OpenAI()
        response = client.chat.completions.parse(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a professional, friendly, and helpful AI assistant."},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )
        # print("Greeting response:", response)
        return response.choices[0].message.content.strip()
    except Exception as e:
        enhanced_logger.error(f"Error Generating Greeting: {e}",exc_info=True)
        return ""  # Default to troubleshooting on error

def analyze_cloudwatch_logs(logs: list,user_query:str=""):
    try:
        import openai
        
        prompt = analyze_cloudwatch_logs_prompt_template.format(logs=logs,user_query=user_query)
        # print("Prompt sent to LLM:", prompt)
        response = openai.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a Business Impact Analyst with strong technical interpretation skills"},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )
        response_text = response.choices[0].message.content
        
        # Clean response (remove markdown code blocks if present)
        response_text = response_text.strip()
        if response_text.startswith("```json"):
            response_text = response_text[7:]
        if response_text.startswith("```"):
            response_text = response_text[3:]
        if response_text.endswith("```"):
            response_text = response_text[:-3]
        response_text = response_text.strip()
        
        # Parse JSON response
        analysis_data = json.loads(response_text)
        return CloudwatchLogsAnalysis(**analysis_data)
        
    except json.JSONDecodeError as e:
        # Fallback to basic extraction if LLM response isn't valid JSON
        # print(f"JSON decode error: {e}, response: {response_text}")
        enhanced_logger.error(f"JSON decode error: {e}, response: {response_text}",exc_info=True)
        return CloudwatchLogsAnalysis(
            summary="No summary available.",
            where_issue_occurred="No location specified.",
            next_steps=["No next steps available."]
        )
    except Exception as e:
        # print(f"LLM extraction error: {e}")
        enhanced_logger.error(f"LLM extraction error: {e}",exc_info=True)
        # Fallback
        return CloudwatchLogsAnalysis(
            summary="No summary available.",
            where_issue_occurred="No location specified.",
            next_steps=["No next steps available."]
        )



def extract_search_terms_with_llm_cloudwatch(user_query: str) -> QueryAnalysis:
    """
    Use LLM to intelligently extract search terms and filters from user query
    """
    try:
        import openai
        prompt = cloudwatch_extract_searchterms_prompt.format(user_query=user_query)
        # print("Prompt sent to LLM:", prompt)
        response = openai.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a log analysis expert. Extract search identifiers and context keywords from user queries."},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )
        response_text = response.choices[0].message.content
        
        # Clean response (remove markdown code blocks if present)
        response_text = response_text.strip()
        if response_text.startswith("```json"):
            response_text = response_text[7:]
        if response_text.startswith("```"):
            response_text = response_text[3:]
        if response_text.endswith("```"):
            response_text = response_text[:-3]
        response_text = response_text.strip()
        
        # Parse JSON response
        analysis_data = json.loads(response_text)
        analysis_data['error_identifiers'] = ["ERROR", "Error", "error", "Exception"]  # Ensure standard errors are always included
        return QueryAnalysis(**analysis_data)
        
    except json.JSONDecodeError as e:
        # Fallback to basic extraction if LLM response isn't valid JSON
        # print(f"JSON decode error: {e}, response: {response_text}")
        enhanced_logger.error(f"JSON decode error: {e}, response: {response_text}",exc_info=True)
        return QueryAnalysis(
            error_identifiers=["ERROR", "Error", "error", "Exception"],
            context_keywords=[user_query]
        )
    except Exception as e:
        # print(f"LLM extraction error: {e}")
        enhanced_logger.error(f"LLM extraction error: {e}",exc_info=True)
        # Fallback
        return QueryAnalysis(
            error_identifiers=["ERROR", "Error", "error", "Exception"],
            context_keywords=[user_query]
        )


def generate_cloudwatch_query(data,limit):
    
    # Extract the lists
    errors = data.get("error_identifiers", [])
    context = data.get("context_keywords", [])

    # print(f"Extracted errors: {errors}, context: {context}")

    if not errors or not context:
        return ""
    
    # Join the lists with the regex OR operator (|)
    error_regex = "|".join(errors)
    # context_regex = "|".join(context) + 
    context_regex = data.get("errorCode","")
    
    # Build the final CloudWatch Query string
    query = (
        "fields @timestamp, @message, @logStream\n"
        f"| filter @message like /{error_regex}/\n"
        f"| filter @message like /{context_regex}/\n"
        "| sort @timestamp desc\n"
        f"| limit {limit}"
    )
    
    return query


def get_time_range_cloudwatch(
    time_range: TimeRange,
    start_time: Optional[datetime],
    end_time: Optional[datetime],
    log_group_creation_time: Optional[datetime] = None,
) -> Tuple[datetime, datetime]:
    """
    Calculate CloudWatch-safe start and end timestamps
    """

    # Always work in UTC (CloudWatch requirement)
    now = datetime.now(timezone.utc)
    # print("Current UTC time:", now)

    # ---- CUSTOM RANGE ----
    if time_range == TimeRange.CUSTOM:
        if not start_time or not end_time:
            raise ValueError("Custom time range requires start_time and end_time")

        # Normalize to UTC
        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)
        if end_time.tzinfo is None:
            end_time = end_time.replace(tzinfo=timezone.utc)

    # ---- PREDEFINED RANGES ----
    else:
        time_deltas = {
            TimeRange.LAST_15_MIN: timedelta(minutes=15),
            TimeRange.LAST_30_MIN: timedelta(minutes=30),
            TimeRange.LAST_1_HOUR: timedelta(hours=1),
            TimeRange.LAST_6_HOURS: timedelta(hours=6),
            TimeRange.LAST_24_HOURS: timedelta(hours=24),
            TimeRange.LAST_7_DAYS: timedelta(days=7),
        }

        delta = time_deltas.get(time_range, timedelta(hours=1))
        end_time = now
        start_time = now - delta

    # ---- HARD CLOUDWATCH GUARDS ----

    # End time cannot be in the future
    if end_time > now:
        end_time = now

    # Start time cannot be before log group creation
    if log_group_creation_time:
        if log_group_creation_time.tzinfo is None:
            log_group_creation_time = log_group_creation_time.replace(
                tzinfo=timezone.utc
            )

        if start_time < log_group_creation_time:
            start_time = log_group_creation_time

    # Ensure start < end (CloudWatch hard requirement)
    if start_time >= end_time:
        start_time = end_time - timedelta(minutes=1)

    return start_time, end_time

def run_cloudwatch_query_for_loggroup(
    log_group: str,
    cw_query: str,
    start_time: datetime,
    end_time: datetime,
):
    enhanced_logger.info(f"Running CloudWatch query for log group: {log_group}")
    response = get_logs_client().start_query(
        logGroupName=log_group,
        startTime=int(start_time.timestamp()),
        endTime=int(end_time.timestamp()),
        queryString=cw_query
    )
    enhanced_logger.info(f"Started query for {log_group} after getting response")

    query_id = response["queryId"]

    max_wait = 60
    waited = 0
    

    while waited < max_wait:
        results = get_logs_client().get_query_results(queryId=query_id)

        if results["status"] == "Complete":
            break
        if results["status"] in {"Failed", "Cancelled"}:
            raise Exception(f"Query {results['status']} for {log_group}")

        time.sleep(2.5)
        waited += 1

    if results["status"] != "Complete":
        raise TimeoutError(f"Timeout querying {log_group}")

    log_entries = []
    for result in results["results"]:
        entry = {}
        for field in result:
            if field["field"] == "@timestamp":
                entry["timestamp"] = field["value"]
            elif field["field"] == "@message":
                entry["message"] = field["value"]
            elif field["field"] == "@logStream":
                entry["log_stream"] = field["value"]

        if entry:
            log_entries.append(CloudWatchLogEntry(**entry))

    return {
        "log_group": log_group,
        "query_id": query_id,
        "logs": log_entries
    }

def get_aws_encoded_log_group(log_group: str) -> str:
    """Helper to encode log group names for AWS Console URLs."""
    once_encoded = quote(log_group, safe="")

    # Second encode: % → %25 (results in %252F)
    double_encoded = quote(once_encoded, safe="")

    # AWS console replaces % with $
    aws_encoded = double_encoded.replace("%", "$")
    return aws_encoded

def get_sources_from_logs(logs_result):
    extracted_logs = []

    for entry in logs_result:
        # CloudWatchPerLogGroupResult uses attributes, not dict keys
        log_group = getattr(entry, "log_group", None)
        aws_encoded_group = get_aws_encoded_log_group(log_group)


        for log in getattr(entry, "logs", []):
            extracted_logs.append({
                "service": (
                    "Python Backend Service"
                    if log_group == "/aws/ec2/agentic-itsm/python/dev"
                    else "Node Backend Service"
                ),
                "cloudwatch_url": f"{os.getenv('AWS_CLOUDWATCH_BASEURL')}?region={os.getenv('AWS_REGION')}#logsV2:log-groups/log-group/{aws_encoded_group}/log-events/{getattr(log, 'log_stream', '')}",
                "log_group": log_group,
                "log_stream": getattr(log, "log_stream", None),
                "timestamp": getattr(log, "timestamp", None)
            })
            break  # keep only one log per log group

    return extracted_logs