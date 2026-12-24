import os
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from dotenv import load_dotenv
from logger import enhanced_logger
from config import config

# Database connection setup
client = None
database = None
bucket = None

def connect_to_mongo():
    """Connect to MongoDB and initialize database and bucket."""
    global client, database, bucket
    if client is None:
        enhanced_logger.info("Connecting to MongoDB...")
        try:
            client = AsyncIOMotorClient(config.MONGO_DETAILS)
            database = client[config.DB_NAME]
            bucket = AsyncIOMotorGridFSBucket(database, bucket_name="docs")
            enhanced_logger.info("Successfully connected to MongoDB.")
        except Exception as e:
            enhanced_logger.exception("Failed to connect to MongoDB.", exc_info=e)
            raise

def get_database():
    """Get the MongoDB database instance."""
    if database is None:
        connect_to_mongo()
    return database

def get_gridfs_bucket():
    """Get the GridFS bucket instance."""
    if bucket is None:
        connect_to_mongo()
    return bucket

def get_mongo_client():
    """Get the MongoDB client instance."""
    if client is None:
        connect_to_mongo()
    return client

def close_mongo_connection():
    """Close the MongoDB connection."""
    global client
    if client:
        client.close()
        enhanced_logger.info("MongoDB connection closed.")
        client = None
