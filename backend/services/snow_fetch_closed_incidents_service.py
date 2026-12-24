# services/snow_fetch_closed_incidents_service.py
import os
import requests
from requests.auth import HTTPBasicAuth
from dotenv import load_dotenv
from logger import enhanced_logger

load_dotenv()

def get_closed_incidents(keyword = "") -> dict:
    """Fetch closed incidents from ServiceNow endpoint."""
    username = os.getenv("SERVICENOW_USERNAME")
    password = os.getenv("SERVICENOW_PASSWORD")
    base_url = os.getenv("SERVICENOW_BASE_URL", "https://your-instance.service-now.com")
    endpoint = f"/api/x_itsm/agentic_itsm_incident_create/query?keyword={keyword}"
    url = base_url.rstrip("/") + endpoint
    headers = {"Accept": "application/json"}
    timeout = int(os.getenv("API_TIMEOUT", 15))

    if not username or not password:
        enhanced_logger.error("Missing ServiceNow credentials.")
        return {"error": "Missing credentials"}

    try:
        response = requests.get(url, headers=headers, auth=HTTPBasicAuth(username, password), timeout=timeout)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        enhanced_logger.error(f"Failed to fetch incidents: {e}",exc_info=True)
        return {"error": str(e)}

    try:
        data = response.json()
        print("*"*80)
    except ValueError:
        enhanced_logger.error("Invalid JSON in response.")
        return {"error": "Invalid JSON"}

    enhanced_logger.info("Fetched closed incidents successfully.")
    return data
