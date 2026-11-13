import faiss
import numpy as np
import hashlib
import os
import asyncio
from typing import List, Optional, Tuple, Dict

from utils.database import get_database
from logger import enhanced_logger, log_execution_time
from config import config

class FAISSManager:
    """
    High-performance, non-blocking FAISS manager for asyncio applications.
    
    This manager uses a lock-free read and atomic-swap write pattern to ensure
    maximum concurrency for read operations (like search) while maintaining data
    consistency during updates. All CPU-bound work (FAISS operations) is offloaded
    to a thread pool to keep the main event loop responsive.
    """
    _instance = None
    _creation_lock = asyncio.Lock()
    EMBEDDING_DIM = config.EMBEDDING_DIM

    @classmethod
    async def get_instance(cls):
        """
        Asynchronously gets the singleton instance, creating and initializing it
        on the first call. This is the only safe way to get the manager.
        """
        if cls._instance is None:
            async with cls._creation_lock:
                if cls._instance is None:
                    # Create the instance and initialize its attributes
                    instance = super().__new__(cls)
                    instance._faiss_index = None
                    instance._local_chunks = []
                    instance._current_data_hash = None
                    instance._is_loaded = False
                    # A single lock to prevent concurrent update operations
                    instance._update_lock = asyncio.Lock()
                    cls._instance = instance
                    enhanced_logger.info("FAISSManager singleton created.")
        return cls._instance

    # --- Lock-Free Properties for Instant Read Access ---
    
    @property
    def faiss_index(self) -> Optional[faiss.Index]:
        """Lock-free access to the current FAISS index."""
        return self._faiss_index

    @property
    def local_chunks(self) -> List[Dict]:
        """Lock-free access to the current list of chunks."""
        return self._local_chunks.copy()

    @property
    def is_loaded(self) -> bool:
        """Lock-free check if the index has been loaded at least once."""
        return self._is_loaded

    # --- Core Methods ---
    
    @log_execution_time(logger_method='debug')
    async def load_embeddings_to_faiss(self, force_reload: bool = False) -> None:
        """
        Loads or updates the FAISS index from the database. This is the primary
        write operation and is protected by a lock to prevent race conditions.
        """
        # Use a lock to ensure only one update task runs at a time.
        async with self._update_lock:
            if not force_reload and self.is_loaded:
                # Double-check the hash to see if an update is truly needed
                new_hash = await self._calculate_data_hash()
                if new_hash == self._current_data_hash:
                    enhanced_logger.info("FAISS index is already up-to-date.")
                    return
            
            enhanced_logger.info("Updating FAISS index from database...")
            
            # 1. Build the new index and chunks in the background.
            #    This is the slow part, but it doesn't block readers,
            #    who can continue using the old index.
            new_index, new_chunks, new_hash = await self._build_new_index_from_db()

            # 2. Perform the "atomic swap". This is extremely fast.
            #    We replace the old objects with the fully-built new ones.
            self._faiss_index = new_index
            self._local_chunks = new_chunks
            self._current_data_hash = new_hash
            self._is_loaded = True

            vector_count = new_index.ntotal if new_index else 0
            enhanced_logger.info(
                "FAISS index update complete.",
                extra_data={"total_vectors": vector_count, "total_chunks": len(new_chunks)}
            )

    def is_faiss_ready(self) -> bool:
        """
        Checks if the index is loaded and contains data. Lock-free.
        """
        return (
            self.is_loaded and
            self._faiss_index is not None and
            self._faiss_index.ntotal > 0
        )

    async def ensure_faiss_loaded(self) -> None:
        """
        Ensures the FAISS index is loaded, triggering a load if it's not ready.
        """
        if not self.is_faiss_ready():
            await self.load_embeddings_to_faiss()

    # --- Private Helper Methods ---

    async def _calculate_data_hash(self) -> str:
        """Fetches identifiers from DB and calculates a hash of the current data state."""
        database = get_database()
        cursor = database.docs_embeddings.find({}, {"_id": 1, "file_id": 1})
        data_items = [f"{doc['_id']}_{doc['file_id']}" async for doc in cursor]

        if not data_items:
            return ""

        def _blocking_hash():
            data_items.sort()
            data_string = "_".join(data_items)
            return hashlib.md5(data_string.encode()).hexdigest()

        # Offload hashing to thread pool as it can be CPU-intensive for large datasets
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _blocking_hash)

    async def _build_new_index_from_db(self) -> Tuple[Optional[faiss.Index], List[Dict], str]:
        """
        Performs the heavy lifting of fetching data from MongoDB and building a new
        FAISS index in a thread pool to avoid blocking the event loop.
        """
        database = get_database()
        cursor = database.docs_embeddings.find({})
        
        vectors = []
        chunks = []
        data_items_for_hash = []

        async for doc in cursor:
            embedding = doc.get("embedding")
            if isinstance(embedding, list) and len(embedding) == self.EMBEDDING_DIM:
                vectors.append(embedding)
                chunks.append({
                    "text": doc.get("text", ""),
                    "filename": doc.get("filename", "Unknown"),
                    "file_id": str(doc.get("file_id", ""))
                })
                data_items_for_hash.append(f"{doc['_id']}_{doc['file_id']}")

        if not vectors:
            enhanced_logger.warning("No valid embeddings found in the database.")
            return None, [], ""

        def _blocking_build_and_hash():
            # Build the FAISS Index (CPU-bound)
            new_index = faiss.IndexFlatL2(self.EMBEDDING_DIM)
            new_index.add(np.array(vectors, dtype=np.float32))
            
            # Calculate the hash (CPU-bound)
            data_items_for_hash.sort()
            data_string = "_".join(data_items_for_hash)
            data_hash = hashlib.md5(data_string.encode()).hexdigest()
            
            # Save the index to disk for persistence (I/O-bound, but fine in executor)
            try:
                faiss.write_index(new_index, "faiss.index")
            except Exception as e:
                enhanced_logger.error(f"Failed to write FAISS index to disk: {e}",exc_info=True)

            return new_index, data_hash

        loop = asyncio.get_running_loop()
        new_index, data_hash = await loop.run_in_executor(None, _blocking_build_and_hash)
        
        return new_index, chunks, data_hash


# --- Global Helper for Singleton Access ---

_faiss_manager_instance: Optional[FAISSManager] = None

async def get_manager() -> FAISSManager:
    """Helper to get and cache the async-initialized manager instance."""
    global _faiss_manager_instance
    if _faiss_manager_instance is None:
        _faiss_manager_instance = await FAISSManager.get_instance()
    return _faiss_manager_instance


# --- Backward Compatibility Functions (Now Async) ---
# Note: These functions must now be called with 'await'

async def get_faiss_index() -> Optional[faiss.Index]:
    """Get the FAISS index instance."""
    manager = await get_manager()
    return manager.faiss_index

async def get_local_chunks() -> List[Dict]:
    """Get the local chunks list."""
    manager = await get_manager()
    return manager.local_chunks

async def is_faiss_ready() -> bool:
    """Check if FAISS index is loaded and ready for use."""
    manager = await get_manager()
    return manager.is_faiss_ready()

async def load_embeddings_to_faiss(force_reload: bool = False):
    """Load embeddings to FAISS."""
    manager = await get_manager()
    await manager.load_embeddings_to_faiss(force_reload)

async def ensure_faiss_loaded():
    """Ensure FAISS index is loaded."""
    manager = await get_manager()
    await manager.ensure_faiss_loaded()
