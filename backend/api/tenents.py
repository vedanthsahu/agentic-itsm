from fastapi import APIRouter, Depends, HTTPException
from utils.database import get_database
from utils.login import LoggedInUser, current_user
 
router = APIRouter()
 
@router.get("/doc-category")
async def get_doc_categories(user: LoggedInUser = Depends(current_user)):
    """
    Return all document categories of the person's tenant.
    Example response:
    {
        "category": [
            "Public",
            "Finance-public",
            "HR-private",
            "Finance-private",
            "HR-public"
        ]
    }
    """
    db = get_database()
   
    doc = await db.category.find_one({"tenantId": user.tenant_id})
   
    if not doc:
        raise HTTPException(status_code=404, detail="Tenant categories not found")
   
    return {"category": doc.get("category", [])}