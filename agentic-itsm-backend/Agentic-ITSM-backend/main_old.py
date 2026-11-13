from typing import Union
from fastapi import FastAPI, UploadFile, File, HTTPException
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from motor.motor_asyncio import AsyncIOMotorClient
import os
from dotenv import load_dotenv

app = FastAPI()

load_dotenv()
MONGO_DETAILS = os.getenv("MONGO_DETAILS")
if not MONGO_DETAILS:
    raise ValueError("MONGO_DETAILS not found in .env or environment variables")

client = AsyncIOMotorClient(MONGO_DETAILS)
database = client.chatbot
bucket = AsyncIOMotorGridFSBucket(database, bucket_name="docs")

@app.post("/upload/")
async def upload_file(file: UploadFile = File(...)):
    try:
        contents = await file.read()
        grid_in = await bucket.upload_from_stream(file.filename, contents)
        return {"message": "File uploaded", "file_id": str(grid_in)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {e}")

@app.get("/files/")
async def list_files():

    files = []
    cursor = database.docs.files.find()

    async for doc in cursor:
        files.append({
            # "file_id": str(doc["_id"]),
            "filename": doc.get("filename"),
            "created_time" : doc.get("uploadDate")
            # "length": doc.get("length"),
            # "content_type": doc.get("contentType")
        })

    return files

@app.get("/")
async def read_root():
    items = []
    async for item in database["test"].find():
        item["_id"] = str(item["_id"])
        items.append(item)
        print(item["name"])
    # return {"Hello" : "World!"}
    return items

@app.get("/name")
def get_name():
    return 'Hello Agentic ITSM!!!!!'

@app.get("/items/{item_id}")
def read_item(item_id: int, q: Union[str, None] = None):
    return {"item_id": item_id, "q": q}