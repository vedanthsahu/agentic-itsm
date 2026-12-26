import os
from fastapi import APIRouter, HTTPException
from utils.database import get_database
from logger import enhanced_logger, log_execution_time
 
router = APIRouter()

@router.get("/snow_categories")
@log_execution_time(logger_method='info')
async def get_snow_categories():
    try:
        db = get_database()
        data = await db["configurations"].find_one(
            {"name": "snow_categories"},
            {"_id": 0} 
            )
        if not data:
            raise HTTPException(
                status_code=404,
                detail="No Snow category data found"
            )
        
        return {"snow_categories": data}

    except HTTPException:
        raise
    except Exception as e:
        enhanced_logger.error(f"Error in get_snow_categories: {str(e)}",exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
