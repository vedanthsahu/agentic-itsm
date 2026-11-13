from typing import Union
from fastapi import FastAPI, Query, UploadFile, File, HTTPException
from bson import ObjectId
import io
import os
from dotenv import load_dotenv
from fastapi import UploadFile
import fitz
import openai
import torch
import faiss
import numpy as np
from pydantic import BaseModel
from models import AskRequest
from pdf_reader import extract_text_from_pdf
from text_chunker import chunk_text_by_newlines
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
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

openai.api_key = os.getenv("OPENAI_API_KEY")

# Assume dimension of MiniLM embeddings
EMBEDDING_DIM = 384  
faiss_index = faiss.IndexFlatL2(EMBEDDING_DIM)
local_chunks = []

# @app.post("/upload/")
# async def upload_file(file: UploadFile = File(...)):
#     try:
#         contents = await file.read()
#         grid_in = await bucket.upload_from_stream(file.filename, contents)
#          # await process_data(file)
#         return {"message": "File uploaded", "file_id": str(grid_in)}
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"Upload failed: {e}")


# Helper function to extract text from the uploaded PDF

@app.on_event("startup")
async def startup_event():
    await load_embeddings_to_faiss()

async def load_embeddings_to_faiss():
    global faiss_index, local_chunks

    if os.path.exists("faiss.index"):
        faiss_index = faiss.read_index("faiss.index")
        print("FAISS index loaded from disk.")
        
        # Load associated text chunks from MongoDB
        local_chunks.clear()
        cursor = database.docs_embeddings.find({}).sort("chunk_index", 1)
        async for doc in cursor:
            local_chunks.append(doc["text"])
        print(f"Loaded {len(local_chunks)} chunks from MongoDB.")
    else:
        print("No FAISS index found on disk. Rebuilding...")
        faiss_index.reset()
        local_chunks.clear()
        cursor = database.docs_embeddings.find({})
        vectors = []

        async for doc in cursor:
            embedding = doc["embedding"]
            vectors.append(embedding)
            local_chunks.append(doc["text"])

        if vectors:
            faiss_index.add(np.array(vectors).astype("float32"))
            faiss.write_index(faiss_index, "faiss.index")
            print(f"Built and saved FAISS index with {len(vectors)} vectors.")

def extract_text_from_pdf(file_stream: io.BytesIO) -> str:
    try:
        with fitz.open(stream=file_stream, filetype="pdf") as doc:
            full_text = ""
            for page in doc:
                full_text += page.get_text()
        return full_text
    except Exception as e:
        raise Exception(f"Failed to extract text from PDF: {e}")

# Helper function to chunk the extracted text
def chunk_text_by_newlines(text: str, chunk_size: int = 1000, overlap: int = 200) -> list[str]:
    lines = text.splitlines()
    chunks = []
    current_chunk = ""

    for line in lines:
        if len(current_chunk) + len(line) < chunk_size:
            current_chunk += line + "\n"
        else:
            # Handle overlap if we reach max chunk size
            chunks.append(current_chunk.strip())
            current_chunk = line + "\n"
    if current_chunk:
        chunks.append(current_chunk.strip())
    return chunks

# Process the uploaded file, extracting text and chunking it
async def process_uploaded_file(file: UploadFile) -> list[str]:
    """
    Process the uploaded file: extract text and chunk it.
    
    Args:
        file (UploadFile): The uploaded file.

    Returns:
        List[str]: A list of text chunks extracted from the file.
    """
    # Only handle PDFs
    if file.content_type == "application/pdf":
        contents = await file.read()
        text = extract_text_from_pdf(io.BytesIO(contents))  # Convert to file-like object from bytes
        # Chunk the text into manageable parts
        chunks = chunk_text_by_newlines(text, chunk_size=1000, overlap=200)
        return chunks
    else:
        raise ValueError("Unsupported file type: Only PDF files are allowed.")

# Function to store embeddings in MongoDB
async def store_embeddings(file_id: str, chunks: list[str], embeddings: torch.Tensor):
    """
    Store text chunks and their embeddings in MongoDB.
    
    Args:
        file_id (str): The ID of the uploaded file in GridFS.
        chunks (list[str]): The list of text chunks.
        embeddings (torch.Tensor): The embeddings for each chunk.
    """
    # Prepare documents for MongoDB
    docs = []
    for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
        docs.append({
            "file_id": ObjectId(file_id),  # Use ObjectId for file reference
            "chunk_index": i,
            "text": chunk,
            "embedding": embedding.tolist()  # Convert tensor to list for BSON storage
        })
    
    # Insert into MongoDB collection 'docs_embeddings'
    await database.docs_embeddings.insert_many(docs)

# The main upload route


@app.post("/ask/")
async def ask_question(request: AskRequest):
    try:
        query_embedding = retrieval_model.encode(request.question, convert_to_tensor=False)
        query_embedding = np.array([query_embedding]).astype("float32")

        D, I = faiss_index.search(query_embedding, request.top_k)
        retrieved_chunks = [local_chunks[i] for i in I[0] if i < len(local_chunks)]

        if not retrieved_chunks:
            return {
                "answer": None,
                "message": "No relevant content found in the documents."
            }

        context = "\n\n".join(retrieved_chunks)
        prompt_messages = [
            {"role": "system", "content": "You are a helpful assistant. Use the document context to answer the user's question."},
            {"role": "user", "content": f"Document Context:\n{context}\n\nQuestion:\n{request.question}"}
        ]

        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=prompt_messages,
            max_tokens=512,
            temperature=0.7
        )

        answer = response['choices'][0]['message']['content'].strip()

        print("Generated Answer:\n", answer)
        return {
            "question": request.question,
            "answer": answer,
            "source_chunks": retrieved_chunks
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate answer: {str(e)}")


@app.post("/upload/")
async def upload_file(file: UploadFile = File(...)):
    try:
        # Read the file content and upload it to GridFS
        contents = await file.read()
        file.file.seek(0)  # Reset after read for re-use
        grid_in = await bucket.upload_from_stream(file.filename, contents)
        
        # Process the uploaded file into chunks
        text_chunks = await process_uploaded_file(file)
        
        # Generate embeddings for each chunk of text
        chunk_embeddings = retrieval_model.encode(text_chunks, convert_to_tensor=True)
        
        # Store the embeddings in MongoDB
        await store_embeddings(str(grid_in), text_chunks, chunk_embeddings)
        
        # Return a response with file ID and number of chunks
        return {
            "message": "File uploaded and processed successfully",
            "file_id": str(grid_in),
            "num_chunks": len(text_chunks)
        }
    
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))  # Handle unsupported file types
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {e}")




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