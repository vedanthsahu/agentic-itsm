import os
import requests
from requests.auth import HTTPBasicAuth
from dotenv import load_dotenv
from logger import enhanced_logger

load_dotenv()

def create_snow_ticket(payload: dict) -> dict:
    """Create a ServiceNow incident ticket via API call."""
    base_url = os.getenv("SERVICENOW_BASE_URL", "https://your-instance.service-now.com")
    create_endpoint = "/api/x_itsm/agentic_itsm_incident_create"
    final_url = base_url + create_endpoint
    user = os.getenv("SERVICENOW_USERNAME")
    password = os.getenv("SERVICENOW_PASSWORD")
    timeout = int(os.getenv("API_TIMEOUT", 15))
    headers = {"Content-Type": "application/json"}

    if not final_url or not user or not password:
        enhanced_logger.error("Missing ServiceNow environment variables")
        return {"error": "ServiceNow configuration incomplete"}

    try:
        response = requests.post(
            final_url,
            json=payload,
            headers=headers,
            auth=HTTPBasicAuth(user, password),
            timeout=timeout
        )
        response.raise_for_status()
        data = response.json()
        enhanced_logger.info(f"Ticket created successfully: {data}")
        return data
    except requests.exceptions.RequestException as e:
        enhanced_logger.error(f"Create ticket API failed: {e}",exc_info=True)
        return {"error": str(e)}
