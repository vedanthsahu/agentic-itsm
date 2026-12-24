import asyncio
import json
import time
from typing import List, Optional, Dict, Any
import numpy as np
from fastapi import HTTPException
from pymilvus import AsyncMilvusClient, DataType
import hashlib

from logger import enhanced_logger, log_execution_time
from config import config


# After a failed connection, requests fail at once for this long instead of each waiting for the timeout.
RECONNECT_PAUSE_SECONDS = 10
_retry_connection_at = 0.0


def search_unavailable() -> HTTPException:
    """Tells the caller that search is down, instead of letting it look like "nothing found"."""
    return HTTPException(status_code=503, detail="Document search is temporarily unavailable. Please try again later.")


class MilvusManager:
    """
    High-performance Milvus manager for vector search operations.
    This replaces the FAISS implementation with Milvus for better scalability.
    """
    _instance = None
    _creation_lock = asyncio.Lock()
    EMBEDDING_DIM = config.EMBEDDING_DIM
    COLLECTION_NAME = config.MILVUS_COLLECTION_NAME
    
    # Milvus connection details
    MILVUS_HOST = config.MILVUS_HOST
    MILVUS_PORT = config.MILVUS_PORT

    def __init__(self):
        self.client = None
        self._is_loaded = False
        self._current_data_hash = None
        self._update_lock = asyncio.Lock()

    @classmethod
    async def get_instance(cls):
        """
        Asynchronously gets the singleton instance, creating and initializing it
        on the first call.
        """
        global _retry_connection_at
        if cls._instance is None:
            async with cls._creation_lock:
                if cls._instance is None:
                    if time.monotonic() < _retry_connection_at:
                        raise ConnectionError("Milvus did not answer a moment ago")
                    instance = cls()
                    try:
                        await instance._initialize_client()
                    except Exception:
                        _retry_connection_at = time.monotonic() + RECONNECT_PAUSE_SECONDS
                        raise
                    cls._instance = instance
                    enhanced_logger.info("MilvusManager singleton created.")
        return cls._instance

    async def _initialize_client(self):
        """Initialize the Milvus client and ensure collection exists."""
        try:
            uri = f"http://{self.MILVUS_HOST}:{self.MILVUS_PORT}"
            self.client = AsyncMilvusClient(uri=uri)
            
            # Check if collection exists and create if not. This is the first call that connects, and
            # the client itself waits forever for a server that is down.
            exists = await asyncio.wait_for(
                self.client.has_collection(collection_name=self.COLLECTION_NAME),
                timeout=config.MILVUS_CONNECT_TIMEOUT_SECONDS,
            )
            if not exists:
                enhanced_logger.info(f"Creating Milvus collection: {self.COLLECTION_NAME}")
                await self.client.create_collection(
                    collection_name=self.COLLECTION_NAME,
                    dimension=self.EMBEDDING_DIM,
                    metric_type="L2",
                    auto_id=True,
                    enable_dynamic_field=True
                )
                enhanced_logger.info(f"Collection {self.COLLECTION_NAME} created successfully.")
            else:
                enhanced_logger.info(f"Collection {self.COLLECTION_NAME} already exists.")
                
        except Exception as e:
            enhanced_logger.exception("Failed to initialize Milvus client", exc_info=e)
            if self.client is not None:
                await self.client.close()
            raise

    @log_execution_time(logger_method='debug')
    async def load_embeddings_to_milvus(self, force_reload: bool = False) -> None:
        """
        Load embeddings from MongoDB into Milvus. This will be called during startup
        to migrate existing data from MongoDB to Milvus.
        """
        async with self._update_lock:
            if not force_reload and self._is_loaded:
                new_hash = await self._calculate_data_hash()
                if new_hash == self._current_data_hash:
                    enhanced_logger.info("Milvus index is already up-to-date.")
                    return
            
            enhanced_logger.info("Loading embeddings from MongoDB to Milvus...")
            
            # Import here to avoid circular imports
            from utils.database import get_database
            
            database = get_database()
            cursor = database.docs_embeddings.find({})
            
            # Prepare data for Milvus insertion
            entities = []
            async for doc in cursor:
                embedding = doc.get("embedding")
                if isinstance(embedding, list) and len(embedding) == self.EMBEDDING_DIM:
                    # Without tenant_id and category, filtered searches cannot find the row.
                    access = {key: doc[key] for key in ("tenant_id", "category") if doc.get(key)}
                    entities.append({
                        **access,
                        "text": doc.get("text", ""),
                        "filename": doc.get("filename", "Unknown"),
                        "file_id": str(doc.get("file_id", "")),
                        "chunk_index": doc.get("chunk_index", 0),
                        "vector": embedding,
                        "mongo_id": str(doc["_id"])
                    })
            
            if not entities:
                enhanced_logger.warning("No valid embeddings found in MongoDB.")
                return
            
            # Insert data into Milvus
            try:
                # First, clear existing data if force_reload
                if force_reload:
                    await self.client.delete(collection_name=self.COLLECTION_NAME, filter="")
                
                else:
                    existing = await self._existing_mongo_ids([e["mongo_id"] for e in entities])
                    entities = [e for e in entities if e["mongo_id"] not in existing]
                    if not entities:
                        enhanced_logger.info("All MongoDB embeddings are already in Milvus.")
                        self._current_data_hash = await self._calculate_data_hash()
                        self._is_loaded = True

                # Insert new data
                if entities:
                    await self.client.insert(collection_name=self.COLLECTION_NAME, data=entities)
                    enhanced_logger.info(f"Inserted {len(entities)} embeddings into Milvus.")
                    
                    # Update hash and loaded status
                    self._current_data_hash = await self._calculate_data_hash()
                    self._is_loaded = True
                    
            except Exception as e:
                enhanced_logger.exception("Failed to load embeddings into Milvus", exc_info=e)
                raise

    async def _existing_mongo_ids(self, mongo_ids: List[str], batch_size: int = 500) -> set:
        """Which of these MongoDB rows were already copied to Milvus by an earlier start."""
        existing = set()
        for start in range(0, len(mongo_ids), batch_size):
            batch = mongo_ids[start:start + batch_size]
            rows = await self.client.query(
                collection_name=self.COLLECTION_NAME,
                filter=f"mongo_id in {json.dumps(batch)}",
                output_fields=["mongo_id"],
            )
            existing.update(row["mongo_id"] for row in rows)
        return existing

    async def _calculate_data_hash(self) -> str:
        """Calculate hash of current data state from MongoDB."""
        from utils.database import get_database
        
        database = get_database()
        cursor = database.docs_embeddings.find({}, {"_id": 1, "file_id": 1})
        data_items = [f"{doc['_id']}_{doc['file_id']}" async for doc in cursor]

        if not data_items:
            return ""

        def _blocking_hash():
            data_items.sort()
            data_string = "_".join(data_items)
            return hashlib.md5(data_string.encode()).hexdigest()

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _blocking_hash)
    
    @log_execution_time(logger_method='info')
    async def get_entity_count(self) -> int:
        """
        Gets the total number of entities (embeddings) in the Milvus collection.
        """
        try:
            stats = await self.client.get_collection_stats(collection_name=self.COLLECTION_NAME)
            row_count = stats.get('row_count', 0)
            enhanced_logger.info(f"Retrieved entity count from Milvus: {row_count}")
            return row_count
        except Exception as e:
            enhanced_logger.exception(f"Failed to get entity count from Milvus collection '{self.COLLECTION_NAME}'", exc_info=e)
            return 0

    @log_execution_time(logger_method='info')
    async def search_similar_vectors(self, query_embedding: np.ndarray, top_k: int = 20, filter_expression: str = "") -> List[Dict]:
        """
        Search for similar vectors in Milvus.
        
        Args:
            query_embedding: The query embedding vector
            top_k: Number of results to return
            
        Returns:
            List of similar documents with metadata
        """
        try:
            # Convert numpy array to list for Milvus
            query_vector = query_embedding.tolist() if isinstance(query_embedding, np.ndarray) else query_embedding
            
            results = await self.client.search(
                collection_name=self.COLLECTION_NAME,
                data=[query_vector],
                limit=top_k,
                filter=filter_expression,
                timeout=config.MILVUS_SEARCH_TIMEOUT_SECONDS,
                output_fields=["text", "filename", "file_id", "chunk_index", "tenant_id", "category", 
                             "page_number", "section_path", "linked_page_ids", "pdf_id", "covered_pages"]
            )
            
            # Process results
            retrieved_docs = []
            for result in results[0]:
                doc = {
                    "text": result["entity"].get("text", ""),
                    "filename": result["entity"].get("filename", "Unknown"),
                    "file_id": result["entity"].get("file_id", ""),
                    "chunk_index": result["entity"].get("chunk_index", 0),
                    "tenant_id": result["entity"].get("tenant_id", ""),
                    "category": result["entity"].get("category", ""),
                    "distance": result["distance"]
                }
                # Add multimodal metadata if present
                if "page_number" in result["entity"]:
                    doc["page_number"] = result["entity"]["page_number"]
                if "section_path" in result["entity"]:
                    doc["section_path"] = result["entity"]["section_path"]
                if "linked_page_ids" in result["entity"]:
                    doc["linked_page_ids"] = result["entity"]["linked_page_ids"]
                if "pdf_id" in result["entity"]:
                    doc["pdf_id"] = result["entity"]["pdf_id"]
                if "covered_pages" in result["entity"]:
                    doc["covered_pages"] = result["entity"]["covered_pages"]
                retrieved_docs.append(doc)
            
            enhanced_logger.info(f"Milvus search completed. Found {len(retrieved_docs)} documents.")
            return retrieved_docs
            
        except Exception as e:
            enhanced_logger.exception("Failed to search in Milvus", exc_info=e)
            raise search_unavailable() from e

    @log_execution_time(logger_method='info')
    async def insert_embeddings(self, embeddings_data: List[Dict]) -> None:
        """
        Insert new embeddings into Milvus.
        
        Args:
            embeddings_data: List of dictionaries containing embedding data
        """
        try:
            if not embeddings_data:
                enhanced_logger.warning("No embeddings data provided for insertion.")
                return
            
            # Prepare entities for insertion
            entities = []
            for data in embeddings_data:
                entity = {
                    "text": data.get("text", ""),
                    "filename": data.get("filename", "Unknown"),
                    "file_id": data.get("file_id", ""),
                    "chunk_index": data.get("chunk_index", 0),
                    "vector": data.get("embedding"),
                    "tenant_id": data.get("tenant_id"), 
                    "category": data.get("category"),
                    "mongo_id": data.get("mongo_id", "")
                }
                # Add multimodal metadata fields if present
                if "page_number" in data:
                    entity["page_number"] = data["page_number"]
                if "section_path" in data:
                    entity["section_path"] = data["section_path"]
                if "linked_page_ids" in data:
                    entity["linked_page_ids"] = data["linked_page_ids"]
                if "pdf_id" in data:
                    entity["pdf_id"] = data["pdf_id"]
                if "covered_pages" in data:
                    entity["covered_pages"] = data["covered_pages"]
                entities.append(entity)
            
            # Insert into Milvus
            await self.client.insert(collection_name=self.COLLECTION_NAME, data=entities)
            enhanced_logger.info(f"Inserted {len(entities)} new embeddings into Milvus.")
            
            # Update data hash
            self._current_data_hash = await self._calculate_data_hash()
            
        except Exception as e:
            enhanced_logger.exception("Failed to insert embeddings into Milvus", exc_info=e)
            raise

    @log_execution_time(logger_method='info')
    async def delete_embeddings_by_file_id(self, file_id: str) -> int:
        """
        Delete embeddings associated with a specific file_id and return the count.
        
        Args:
            file_id: The file ID to delete embeddings for
        
        Returns:
            The number of embeddings deleted.
        """
        try:
            result = await self.client.delete(
                collection_name=self.COLLECTION_NAME,
                filter=f'file_id == "{file_id}"'
            )
            deleted_count = result.get('delete_count', 0)
            enhanced_logger.info(f"Deleted {deleted_count} embeddings for file_id: {file_id}")
            
            # Update data hash
            self._current_data_hash = await self._calculate_data_hash()
            return deleted_count
            
        except Exception as e:
            enhanced_logger.exception(f"Failed to delete embeddings for file_id: {file_id}", exc_info=e)
            raise

    @log_execution_time(logger_method='info')
    async def clear_collection(self):
        """Drops and recreates the collection to ensure it is completely empty."""
        try:
            if await self.client.has_collection(self.COLLECTION_NAME):
                enhanced_logger.info(f"Dropping Milvus collection: {self.COLLECTION_NAME}")
                await self.client.drop_collection(collection_name=self.COLLECTION_NAME)

            enhanced_logger.info(f"Recreating Milvus collection: {self.COLLECTION_NAME}")
            await self.client.create_collection(
                collection_name=self.COLLECTION_NAME,
                dimension=self.EMBEDDING_DIM,
                metric_type="L2",
                auto_id=True,
                enable_dynamic_field=True
            )

            # Reset the manager's state
            self._is_loaded = True  # It's "loaded" in the sense that the collection exists and is ready, just empty.
            self._current_data_hash = await self._calculate_data_hash()  # Hash will be empty string

            enhanced_logger.info(f"Collection '{self.COLLECTION_NAME}' has been cleared and recreated.")

        except Exception as e:
            enhanced_logger.exception(f"Failed to clear and recreate Milvus collection '{self.COLLECTION_NAME}'", exc_info=e)
            raise


    def is_milvus_ready(self) -> bool:
        """Check if Milvus is ready for use."""
        return self._is_loaded and self.client is not None

    async def ensure_milvus_loaded(self) -> None:
        """Ensure Milvus is loaded, triggering a load if it's not ready."""
        if not self.is_milvus_ready():
            await self.load_embeddings_to_milvus()


# --- Global Helper for Singleton Access ---

_milvus_manager_instance: Optional[MilvusManager] = None

async def get_milvus_manager() -> MilvusManager:
    """Helper to get and cache the async-initialized manager instance."""
    global _milvus_manager_instance
    if _milvus_manager_instance is None:
        try:
            _milvus_manager_instance = await MilvusManager.get_instance()
        except Exception as e:
            raise search_unavailable() from e
    return _milvus_manager_instance


# --- Backward Compatibility Functions (Now Async) ---

async def search_similar_vectors(query_embedding: np.ndarray, top_k: int = 20, filter_expression: str = "") -> List[Dict]:
    """Search for similar vectors in Milvus."""
    manager = await get_milvus_manager()
    return await manager.search_similar_vectors(query_embedding, top_k, filter_expression)

async def insert_embeddings(embeddings_data: List[Dict]) -> None:
    """Insert new embeddings into Milvus."""
    manager = await get_milvus_manager()
    await manager.insert_embeddings(embeddings_data)

async def delete_embeddings_by_file_id(file_id: str) -> int:
    """Delete embeddings associated with a specific file_id."""
    manager = await get_milvus_manager()
    return await manager.delete_embeddings_by_file_id(file_id)

async def is_milvus_ready() -> bool:
    """Check if Milvus is ready for use."""
    manager = await get_milvus_manager()
    return manager.is_milvus_ready()

async def load_embeddings_to_milvus(force_reload: bool = False):
    """Load embeddings to Milvus."""
    manager = await get_milvus_manager()
    await manager.load_embeddings_to_milvus(force_reload)

async def ensure_milvus_loaded():
    """Ensure Milvus is loaded."""
    manager = await get_milvus_manager()
    await manager.ensure_milvus_loaded()

async def clear_milvus_collection():
    """Drops and recreates the main Milvus collection."""
    manager = await get_milvus_manager()
    await manager.clear_collection()

async def get_milvus_entity_count() -> int:
    """Get the total entity count from Milvus."""
    manager = await get_milvus_manager()
    return await manager.get_entity_count()