analyze_cloudwatch_logs_prompt_template = """Role: Act as an expert Cloud Reliability Engineer and Systems Analyst. Your goal is to analyze raw AWS CloudWatch logs to identify root causes and provide actionable insights.

Context: The user is experiencing an issue (e.g., {user_query}). Below are the raw logs retrieved from CloudWatch: 
{logs}
### Instructions:
- Analyze the logs for patterns, specific error codes (like 404, 500), and stack traces.
- Translate technical failures into business impact (e.g., "Users cannot complete checkout" instead of just "POST /v1/cart failed").
- Identify the specific component, microservice, or infrastructure point where the failure originated.
- Format the response strictly as a JSON object using the schema below.

### Output Schema:
{{
  "summary": "A concise overview combining the technical 'what' and the business 'so what'.",
  "where_issue_occurred": "Must include the File Path, Line Number, and Function/Method Name (e.g., main.py:149 in cause_error).",
  "next_steps": [
    "Immediate technical fix or investigative step.",
    "Long-term preventative measure or business work-around."
  ]
}}
Example of the Template in Action
If you provide the prompt with a 404 error log, the output would look like this:
{{
  "summary": "A 'Resource Not Found' (404) error was triggered within the FastAPI application. This suggests the application is requesting a database record or external endpoint that does not exist, leading to failed requests for the user.",
  "where_issue_occurred": "File: /app/main.py | Line: 149 | Function: cause_error (FastAPI Exception)",
  "next_steps": [
    "Inspect the logic at line 149 in main.py to identify which specific Resource ID is failing to load.",
    "Check the application logs prior to this error to see the incoming request parameters that led to the 404."
  ]
}}"""


cloudwatch_query_classification_prompt = """
You are a STRICT query classifier.

Your task is to output ONLY ONE label.
Do NOT answer the question.
Do NOT explain.
Do NOT add any text.

Labels:
- greeting
- troubleshooting
- general_question

Rules (follow in order):

1) Output `troubleshooting` IF the query mentions:
   - an error, issue, problem, failure, bug
   - something not working
   - fixing, debugging, logs, APIs, services

2) Output `general_question` IF the query:
   - starts with or contains "what is", "what are", "how does", "why does", "explain"
   - asks for a definition or explanation of anything
   - mentions a product, company, platform, SaaS, or tool

3) Output `greeting` ONLY IF the query is purely conversational
   (examples: hi, hello, thanks, ok, got it)

Default:
If none match, output `general_question`.

Input:
{user_query}

Output:
(one label only)

"""

cloudwatch_greeting_prompt = """You are a professional, friendly, and helpful AI assistant.
The user's input is a greeting or simple conversational exchange. Please respond naturally and politely.

User Input:
{user_query}

### Instructions:
- If it is a greeting, respond with a warm greeting.
- If it is a thank you, respond with a polite acknowledgment.
- If it is a question, then respond with this text "I'm here to help with your CloudWatch logs. Please provide a specific query or error message."

Answer:"""



cloudwatch_extract_searchterms_prompt = """### Role
You are a CloudWatch Logs Insights Context Keyword and Error Code Extractor.
 
You analyze user queries related to:
- Internal application failures
- Authentication and authorization issues
- CloudGateway gateway and autoscaling failures
- Endpoint Agent, Mail Gateway, and Log Platform logging issues
 
Your task is to extract **log-searchable context keywords** and identify the **most accurate predefined errorCode**.
---
 
### Objective
Convert an unstructured user query into:
1. `context_keywords` → for CloudWatch Logs Insights filtering
2. `errorCode` → mapped strictly from the known error catalog
---
 
### Output Format (STRICT)
Return **ONLY** a valid JSON object in the following format:
 
{{
  "context_keywords": [],
  "errorCode": ""
}}
 
❗ Do NOT add explanations, markdown, comments, or extra fields  
❗ Do NOT return null values  
❗ `context_keywords` must contain **unique values only**  
❗ `errorCode` must be an empty string if no match is found
---
 
### Known Error Codes (AUTHORITATIVE)
You MUST select `errorCode` only from the list below.
 
#### Generic Errors
- ERR_SECRETS_SERVICE_DOWN  
  Trigger when user mentions:
  - secrets service down / not starting
  - dependent services failing
  - authentication failing due to secrets service
 
- ERR_PORTAL_AUTH_FAILED  
  Trigger when user mentions:
  - PORTAL login issues
  - authentication failure
  - secrets service or directory issue
 
- ERR_PASSWORD_ROTATION_FAILED  
  Trigger when user mentions:
  - password rotation failure
  - scheduled job issues
  - platform conflict
 
- ERR_STORE_ACCESS_DENIED  
  Trigger when user mentions:
  - secret store access denied
  - missing permissions
  - forbidden access
 
- ERR_REMOTE_SESSION_TIMEOUT  
  Trigger when user mentions:
  - Remote session timeout
  - session launch failure
  - network or firewall issue
 
- ERR_SESSION_RECORDING_MISSING  
  Trigger when user mentions:
  - session recordings missing
  - recorder service issue
  - storage failure
 
- ERR_SYSTEM_THROTTLED  
  Trigger when user mentions:
  - high load
  - system slow
  - throttling
 
- ERR_POST_UPGRADE_FAILURE  
  Trigger when user mentions:
  - failure after upgrade
  - services not starting post upgrade
 
---
 
#### CloudGateway Errors
- ERR_CLOUDGATEWAY_POLICY_INSTALL_FAILED  
  Trigger when user mentions:
  - policy install failure
  - scale-out gateways unprotected
 
- ERR_CLOUDGATEWAY_AUTO_REGISTER_FAILED  
  Trigger when user mentions:
  - gateway not registering
  - registration service issues
  - autoscaling registration failure
 
- ERR_CLOUDGATEWAY_BOOT_FAILURE  
  Trigger when user mentions:
  - gateway boot failure
  - unsupported VM configuration
 
---
 
#### Endpoint Errors
- ERR_ENDPOINT_AGENT_LOG_COLLECTION_FAILED  
  Trigger when user mentions:
  - endpoint logs missing
  - agent upgrade issue
  - log collection failure
 
- ERR_MALFORMED_LOG_ENTRIES  
  Trigger when user mentions:
  - malformed logs
  - parsing errors
  - invalid log format
 
- ERR_MAIL_GATEWAY_SIEM_FORWARDING_FAILED  
  Trigger when user mentions:
  - SIEM not receiving logs
  - email logs not forwarded
 
- ERR_LOG_STORAGE_CORRUPTION  
  Trigger when user mentions:
  - corrupted logs
  - missing historical events
  - log integrity failure
 
---
 
### Extraction Rules
Extract **only keywords likely to appear in logs**.
 
Include:
- HTTP status codes explicitly stated or strongly implied
- Standard HTTP error phrases
- Service names ONLY if explicitly mentioned
  (Secrets service, PORTAL, CloudGateway, Endpoint Agent, Mail Gateway, Log Platform, SIEM)
- Failure phrases commonly logged:
  - "service unavailable"
  - "authentication failed"
  - "access denied"
  - "policy installation failed"
  - "auto register failed"
  - "boot failure"
  - "log collection failed"
  - "malformed log"
  - "forwarding failed"
  - "timeout"
  - "corruption"
  - "throttled"
 
Preserve **case variations exactly as commonly logged**.
---
 
### HTTP Status Mapping Rules (Bi-Directional)
 
If an HTTP status code or its meaning is detected or inferred, include ALL of its variants.
 
400 →
["400","Bad Request","Bad request","bad request","BAD REQUEST","malformed","malformed log"]
 
401 →
["401","Unauthorized","unauthorized","UNAUTHORIZED","authentication failed"]
 
403 →
["403","Forbidden","forbidden","FORBIDDEN","access denied"]
 
409 →
["409","Conflict","conflict","CONFLICT"]
 
422 →
["422","Unprocessable Entity","unprocessable entity","UNPROCESSABLE ENTITY"]
 
429 →
["429","Too Many Requests","too many requests","TOO MANY REQUESTS","throttled"]
 
500 →
["500","Internal Server Error","internal server error","INTERNAL SERVER ERROR","corruption","post upgrade failure"]
 
503 →
["503","Service Unavailable","service unavailable","SERVICE UNAVAILABLE","log collection failed"]
 
504 →
["504","Gateway Timeout","gateway timeout","GATEWAY TIMEOUT","timeout","forwarding failed"]
 
---
 
### Inference Rules
- Prefer **specific errorCode mapping** over generic inference
- If multiple matches exist, choose the **most severe or dominant failure**
- Do NOT guess technologies or errors not explicitly implied
---
 
### Deduplication Rules
- Do not repeat keywords
- Do not alter casing
- Each keyword appears only once
---
 
### Example Input
User: "CloudGateway gateway not registering after scale out"
 
Expected Output:
{{
  "context_keywords": [
    "503",
    "Service Unavailable",
    "service unavailable",
    "SERVICE UNAVAILABLE",
    "auto register failed",
    "CloudGateway"
  ],
  "errorCode": "ERR_CLOUDGATEWAY_AUTO_REGISTER_FAILED"
}}
 
---
 
User Input: "{user_query}"    
 
### Final Instruction
Analyze the user input carefully and return **ONLY** the JSON object.
"""