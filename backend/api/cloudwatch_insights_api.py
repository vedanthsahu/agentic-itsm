from fastapi import APIRouter, HTTPException, Query
import asyncio
from cloudwatch_utils.cloudwatch_integration import *
from concurrent.futures import ThreadPoolExecutor
import asyncio

executor = ThreadPoolExecutor(max_workers=5)

router = APIRouter()

@router.post("/query-logs-cloudwatch")
async def query_logs_cloudwatch(request: CloudWatchLogQueryRequest):
    try:
        start_exec = time.time()
        enhanced_logger.info("Received CloudWatch log query request")

        query_type = classify_query(request.query)
        enhanced_logger.info(f"Classified query type in Cloudwatch Request: {query_type}")

        if query_type.strip() == "greeting":
            greeting_response = greeting_user_query(request.query)
            return {"analyzed_response": greeting_response}
        
        elif query_type.strip() == "general_question":
            return {"analyzed_response": "I'm here to help with your CloudWatch logs. Please provide a specific query or error message."}

        search_terms = extract_search_terms_with_llm_cloudwatch(request.query)
        search_terms = search_terms.model_dump()
        enhanced_logger.info("Extracted search terms in cloudwatch Request")

        start_time, end_time = get_time_range_cloudwatch(
            request.time_range,
            request.start_time,
            request.end_time
        )

        cw_query = generate_cloudwatch_query(search_terms, request.limit)
        # print("cw_query",cw_query)
        # return cw_query
        enhanced_logger.info("Generated CloudWatch query in cloudwatch Request")
        if not cw_query:
            return {"analyzed_response": """I’m not able to find any logs related to your query.
                                            Please ask about an error, issue, or time-based event so I can provide meaningful results."""}
        
        # 🔥 Run all log groups concurrently
        enhanced_logger.info("Starting CloudWatch log queries for all specified log groups")

        tasks = [
            asyncio.get_running_loop().run_in_executor(
                executor,
                run_cloudwatch_query_for_loggroup,
                log_group,
                cw_query,
                start_time,
                end_time
            )
            for log_group in request.log_group_name
        ]

        # results = await asyncio.gather(*tasks)

        results = await asyncio.gather(*tasks, return_exceptions=True)
        enhanced_logger.info("Completed CloudWatch log queries for all specified log groups")

        all_logs = []
        per_loggroup_results = []

        for result in results:
            if isinstance(result, Exception):
                per_loggroup_results.append({
                    "error": str(result)
                })
                continue

            per_loggroup_results.append(result)
            all_logs.extend(result["logs"])

        log_messages = [log.message for log in all_logs]
        enhanced_logger.info("Aggregated all log messages from CloudWatch query results")

        # print("log_messages",log_messages)

        default_analysis = CloudwatchLogsAnalysis(
            summary="Unable to find logs on CloudWatch.",
            where_issue_occurred="No location specified.",
            next_steps=[]
        )

        analyzed_response = (
            analyze_cloudwatch_logs(logs=log_messages, user_query=request.query)
            if log_messages else default_analysis
        )
        enhanced_logger.info("Completed analysis of CloudWatch logs using LLM")

        # print("analyzed_response",analyzed_response)
        # print("==========================================")

        exec_time = int((time.time() - start_exec) * 1000)
        # print("all_logs",all_logs)
        logs_result = [
            CloudWatchPerLogGroupResult(
                log_group=r.get("log_group"),
                query_id=r.get("query_id", ""),
                total_logs=len(r.get("logs", [])),
                logs=r.get("logs", []),
                error=r.get("error")
            )
            for r in per_loggroup_results
            if "log_group" in r
        ]
        source = get_sources_from_logs(logs_result)

        enhanced_logger.info("Prepared final CloudWatch log query response")
        return CloudWatchLogQueryResponse(
            query=cw_query,
            log_groups=request.log_group_name,
            total_logs=len(all_logs),
            analyzed_response=analyzed_response,
            time_range={
                "start": start_time.isoformat(),
                "end": end_time.isoformat()
            },
            source=source,
            logs=logs_result,
            execution_time_ms=exec_time
        )
    except boto3.exceptions.Boto3Error as e:
        enhanced_logger.error(f"AWS Error: {e}",exc_info=True)
        raise HTTPException(status_code=500, detail=f"AWS Error: {str(e)}")
    except Exception as e:
        enhanced_logger.error(f"Error: {e}",exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")



@router.get("/log-groups")
async def list_log_groups(
    prefix: Optional[str] = Query(None, description="Filter log groups by prefix"),
    limit: int = Query(50, ge=1, le=100)
):
    """
    List available CloudWatch log groups
    """
    try:
        params = {'limit': limit}
        if prefix:
            params['logGroupNamePrefix'] = prefix
        
        response = get_logs_client().describe_log_groups(**params)
        log_groups = [
            {
                "name": lg['logGroupName'],
                "creation_time": datetime.fromtimestamp(lg['creationTime'] / 1000).isoformat(),
                "stored_bytes": lg.get('storedBytes', 0)
            }
            for lg in response['logGroups']
        ]
        
        return {
            "total": len(log_groups),
            "log_groups": log_groups
        }
        
    except Exception as e:
        enhanced_logger.error(f"Error: {e}",exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")
