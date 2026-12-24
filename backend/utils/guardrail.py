import boto3
import os
from typing import Any
from config import config
from logger import enhanced_logger

# Check if guardrail should be skipped (for local development)
SKIP_GUARDRAIL = os.getenv("SKIP_GUARDRAIL", "false").lower() == "true"

# Initialize client lazily to avoid errors at import time
_client = None

def _get_client():
    global _client
    if _client is None:
        _client = boto3.client("bedrock-runtime", region_name=config.GUARDRAIL_REGION)
    return _client


def __normalize_messages(input) -> list[dict[str, Any]]:
    return [{"text": {"text": input}}]

def apply_aws_guardrail(input: str) -> dict[str, Any]:
    """Call AWS Guardrail for input validation.
    
    If SKIP_GUARDRAIL=true or AWS credentials are invalid, 
    the guardrail check is skipped and input is returned as-is.
    """
    result = {
        "prompt": input,
        "action": "NONE",
        "reason": None,
    }
    
    # Skip guardrail if explicitly disabled (for local development)
    if SKIP_GUARDRAIL:
        print("[GUARDRAIL] Skipped - SKIP_GUARDRAIL=true (local development mode)")
        return result
    
    try:
        client = _get_client()
        response = client.apply_guardrail(
            guardrailIdentifier=config.GUARDRAIL_IDENTIFIER,
            guardrailVersion=config.GUARDRAIL_VERSION,
            source="INPUT",
            #outputScope="INTERVENTIONS",
            content=__normalize_messages(input),
        )
    except Exception as e:
        # Handle AWS credential errors gracefully
        error_msg = str(e)
        if "security token" in error_msg.lower() or "credentials" in error_msg.lower() or "UnrecognizedClientException" in error_msg:
            enhanced_logger.warning("[GUARDRAIL] NOT CHECKED: AWS credentials are missing or invalid.")
            return result
        # Re-raise other unexpected errors
        raise
    
    assessments = response["assessments"][0]

    if response["action"] != "NONE":
        # verify if the input is just masked or completely blocked
        content_policy = assessments.get("contentPolicy", None)
        if content_policy is not None:
            # content is blocked
            result["action"] = "BLOCKED"
            reasons = [reason for reason in content_policy["filters"]]
            print(f"AWS Guardrail blocked the input, reasons: {str(reasons)}")
            result["reason"] = reasons[0]

        else:
            # content is masked
            result["action"] = "MASKED"
            result["prompt"] = response["outputs"][0]["text"]
            if assessments.get("sensitiveInformationPolicy", None) is not None:
              result["piiEntities"] = assessments["sensitiveInformationPolicy"]["piiEntities"]
              result["reason"] = "PII Entities Detected, Masked"

    return result