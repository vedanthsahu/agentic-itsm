import os

from fastapi import APIRouter, FastAPI, HTTPException
from logger import enhanced_logger
from pydantic import BaseModel

router = APIRouter()


class ErrorRequest(BaseModel):
    error_type: str
    error_subtype: str = None

ERROR_CATALOG = {
    "Generic_Error": {
    "SECRETS_DOWN": {
        "errorCode": "ERR_SECRETS_SERVICE_DOWN",
        "message": "Secrets service is unavailable. Dependent services cannot authenticate.",
        "httpStatus": 503
    },
    "PORTAL_AUTH": {
        "errorCode": "ERR_PORTAL_AUTH_FAILED",
        "message": "PORTAL authentication failed due to secrets or directory service issue.",
        "httpStatus": 401
    },
    "PASSWORD_ROTATION_FAILED": {
        "errorCode": "ERR_PASSWORD_ROTATION_FAILED",
        "message": "Password rotation failed due to platform configuration conflict.",
        "httpStatus": 409
    },
    "STORE_ACCESS_DENIED": {
        "errorCode": "ERR_STORE_ACCESS_DENIED",
        "message": "User does not have required permissions to access the secret store.",
        "httpStatus": 403
    },
    "REMOTE_TIMEOUT": {
        "errorCode": "ERR_REMOTE_SESSION_TIMEOUT",
        "message": "Remote session launch timed out due to network or firewall restrictions.",
        "httpStatus": 504
    },
    "SESSION_RECORDING_MISSING": {
        "errorCode": "ERR_SESSION_RECORDING_MISSING",
        "message": "Session recordings unavailable due to recorder service or storage failure.",
        "httpStatus": 500
    },
    "SYSTEM_THROTTLED": {
        "errorCode": "ERR_SYSTEM_THROTTLED",
        "message": "System is under high load. Requests are being throttled.",
        "httpStatus": 429
    },
    "POST_UPGRADE_FAILURE": {
        "errorCode": "ERR_POST_UPGRADE_FAILURE",
        "message": "One or more platform services failed after upgrade.",
        "httpStatus": 500
    }
    },
    "Cloudgateway_Error": {
    "CLOUDGATEWAY_POLICY_INSTALL_FAILED": {
        "errorCode": "ERR_CLOUDGATEWAY_POLICY_INSTALL_FAILED",
        "message": "Security policy installation failed on newly scaled CloudGateway gateways during autoscaling.",
        "httpStatus": 500
    },
    "CLOUDGATEWAY_AUTO_REGISTER_FAILED": {
        "errorCode": "ERR_CLOUDGATEWAY_AUTO_REGISTER_FAILED",
        "message": "CloudGateway gateways failed to auto-register with the management server due to a registration service misconfiguration.",
        "httpStatus": 503
    },
    "CLOUDGATEWAY_BOOT_FAILURE": {
    "errorCode": "ERR_CLOUDGATEWAY_BOOT_FAILURE",
    "message": "CloudGateway gateway failed to boot due to unsupported virtual machine configuration.",
    "httpStatus": 422
    }
},
"Endpoint_Error": {
    "ENDPOINT_AGENT_LOG_COLLECTION_FAILED": {
        "errorCode": "ERR_ENDPOINT_AGENT_LOG_COLLECTION_FAILED",
        "message": "Endpoint Agent failed to collect logs from client devices after agent upgrade.",
        "httpStatus": 503
    },
    "MALFORMED_LOG_ENTRIES": {
        "errorCode": "ERR_MALFORMED_LOG_ENTRIES",
        "message": "Log Platform rejected malformed log entries due to non-standard format or encoding mismatch.",
        "httpStatus": 400
    },
    "MAIL_GATEWAY_SIEM_FORWARDING_FAILED": {
        "errorCode": "ERR_MAIL_GATEWAY_SIEM_FORWARDING_FAILED",
        "message": "Mail Gateway security event logs failed to forward to the external SIEM system.",
        "httpStatus": 504
    },
    "LOG_STORAGE_CORRUPTION": {
        "errorCode": "ERR_LOG_STORAGE_CORRUPTION",
        "message": "Log Platform log storage contains corrupted entries resulting in missing historical events.",
        "httpStatus": 500
    }
}
}

def raise_structured_error(error_key: str, error_subtype: str = None):
    error_dict = ERROR_CATALOG.get(error_key)
    error = error_dict.get(error_subtype) if error_subtype else error_dict

    if not error:
        raise HTTPException(
            status_code=500,
            detail={
                "errorCode": "ERR_UNKNOWN",
                "message": "Unknown error occurred.",
                "httpStatus": 500
            }
        )

    raise HTTPException(
        status_code=error["httpStatus"],
        detail=error
    )


@router.post("/cause-error")
def demo_error(request: ErrorRequest):
    try:
        raise_structured_error(request.error_type, request.error_subtype)

    except HTTPException as http_exc:
        error_detail = http_exc.detail

        enhanced_logger.error(
            f"Application error occurred - {error_detail.get("message")}",
            exc_info=True,
            extra_data={
                "errorCode": error_detail.get("errorCode"),
                "message": error_detail.get("message"),
                "httpStatus": error_detail.get("httpStatus"),
            }
        )
        raise http_exc


def add_error_simulation(app: FastAPI) -> None:
    """Anyone who can reach this endpoint can fill the logs with errors, so it is off outside development."""
    if os.getenv("APP_ENV", "production") == "development":
        app.include_router(router, tags=["Error Simulation"])
