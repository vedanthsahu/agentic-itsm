import os
from atlassian import Confluence
from logger import enhanced_logger
from config import config

# Global Confluence client instance
confluence_client = None

def get_confluence_client():
    global confluence_client
    if confluence_client is None:
        try:
            enhanced_logger.info("Initializing Confluence client...")
            confluence_client = Confluence(url=config.CONFLUENCE_URL, username=config.CONFLUENCE_USERNAME, password=config.CONFLUENCE_API_TOKEN)
            enhanced_logger.info("Confluence client initialized successfully.")
            
            return confluence_client
        except Exception as e:
            enhanced_logger.error(f"Failed to initialize Confluence client: {e}",exc_info=True)
            raise
    return confluence_client
