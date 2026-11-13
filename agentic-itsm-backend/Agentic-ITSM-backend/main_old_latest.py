from typing import Union
from fastapi import FastAPI, UploadFile, File, HTTPException
from bson import ObjectId
import io
import os
from dotenv import load_dotenv
from fastapi import UploadFile
from pdf_reader import extract_text_from_pdf
from text_chunker import chunk_text_by_newlines
from text_chunker import chunk_text_by_newlines
from pdf_reader import extract_text_from_pdf
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from motor.motor_asyncio import AsyncIOMotorClient
from fastapi.responses import StreamingResponse
from sentence_transformers import SentenceTransformer, util

# Load a sentence-transformer model globally for efficiency
retrieval_model = SentenceTransformer('all-MiniLM-L6-v2')

app = FastAPI()
load_dotenv()
MONGO_DETAILS = os.getenv("MONGO_DETAILS")
if not MONGO_DETAILS:
    raise ValueError("MONGO_DETAILS not found in .env or environment variables")

client = AsyncIOMotorClient(MONGO_DETAILS)
database = client.chatbot
bucket = AsyncIOMotorGridFSBucket(database, bucket_name="docs")

# @app.post("/upload/")
# async def upload_file(file: UploadFile = File(...)):
#     try:
#         contents = await file.read()
#         grid_in = await bucket.upload_from_stream(file.filename, contents)
#         # await process_data(file)
#         return {"message": "File uploaded", "file_id": str(grid_in)}
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"Upload failed: {e}")


# @router.post("/upload/")
@app.post("/upload/")
async def upload_file(file: UploadFile = File(...)):
    try:
        contents = await file.read()
        file.file.seek(0)  # reset after read for re-use
        grid_in = await bucket.upload_from_stream(file.filename, contents)
        
        # Process the uploaded file into chunks
        text_chunks = await process_uploaded_file(file)
        # print(text_chunks)
        chunk_embeddings = retrieval_model.encode(text_chunks, convert_to_tensor=True)
        print(chunk_embeddings)
        
        # (Optional) You could store the chunks in a DB, return them, etc.
        return {
            "message": "File uploaded and processed successfully",
            "file_id": str(grid_in),
            "num_chunks": len(text_chunks)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {e}")



def bytes_reader(data: bytes):
    return io.BytesIO(data)


async def process_uploaded_file(file: UploadFile) -> list[str]:
    """
    Process the uploaded file: extract text and chunk it.

    Args:
        file (UploadFile): The uploaded file.

    Returns:
        List[str]: A list of text chunks extracted from the file.
    """
    # Currently handles only PDFs
    if file.content_type == "application/pdf":
        contents = await file.read()
        text = extract_text_from_pdf(bytes_reader(contents))  # helper for file-like from bytes
        chunks = chunk_text_by_newlines(text, chunk_size=1000, overlap=200)
        return chunks
    else:
        raise ValueError("Unsupported file type")



@app.get("/files/")
async def list_files():

    files = []
    cursor = database.docs.files.find()

    async for doc in cursor:
        files.append({
            "file_id": str(doc["_id"]),
            "filename": doc.get("filename"),
            "created_time" : doc.get("uploadDate"),
            # "length": doc.get("length"),
            "content_type": doc.get("contentType")
        })

    return files


@app.get("/files/{file_id}/download")
async def download_file(file_id: str):
    # Ensure the file_id is valid
    if not ObjectId.is_valid(file_id):
        raise HTTPException(status_code=400, detail="Invalid file ID")

    # Retrieve the file metadata from `docs.files`
    file_doc = await database.docs.files.find_one({"_id": ObjectId(file_id)})
    
    if file_doc is None:
        raise HTTPException(status_code=404, detail="File not found")

    # Prepare the file for download using StreamingResponse
    grid_out = await bucket.open_download_stream(ObjectId(file_id))

    # Return the file content in the response
    return StreamingResponse(grid_out, media_type=file_doc.get("contentType"),
                             headers={"Content-Disposition": f"attachment; filename={file_doc['filename']}"})