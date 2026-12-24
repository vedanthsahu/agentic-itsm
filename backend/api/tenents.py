from fastapi import APIRouter, HTTPException
from utils.database import get_database
 
router = APIRouter()
 
@router.get("/doc-category")
async def get_doc_categories(tenant_id: str):
    """
    Return all document categories for a given tenant.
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
    print(db)
   
    doc = await db.category.find_one({"tenantId": tenant_id})
   
    if not doc:
        raise HTTPException(status_code=404, detail="Tenant categories not found")
   
    return {"category": doc.get("category", [])}