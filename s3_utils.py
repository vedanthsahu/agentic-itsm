import os
import logging
import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)

# Global thread-safe S3 client
s3_client = boto3.client(
    "s3",
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    region_name=os.getenv("AWS_REGION", "ap-south-1"),
)


def check_bucket_exists(bucket_name: str) -> bool:
    """Check if an S3 bucket exists."""
    try:
        s3_client.head_bucket(Bucket=bucket_name)
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] == "404":
            return False
        logger.error(f"Error checking bucket {bucket_name}: {e}")
        return False


def upload_file_to_s3(file_obj, bucket_name: str, key: str) -> str:
    """Upload a file-like object to S3. Returns the S3 key."""
    try:
        file_obj.seek(0)
        s3_client.upload_fileobj(file_obj, bucket_name, key)    
        return key
    except Exception as e:
        logger.exception(f"Failed to upload to S3: {e}")
        raise


def generate_presigned_url(bucket_name: str, key: str, expiration: int = 3600) -> str:
    """Generate a presigned URL for accessing an S3 object."""
    try:
        return s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket_name, "Key": key},
            ExpiresIn=expiration,
        )
    except Exception as e:
        logger.exception(f"Failed to generate presigned URL for {key}: {e}")
        raise
def delete_file_from_s3(bucket_name: str, key: str) -> bool:
    """Delete a file from S3 by bucket and key."""
    try:
        s3_client.delete_object(Bucket=bucket_name, Key=key)
        logger.info(f"Deleted file from S3: bucket={bucket_name}, key={key}")
        return True
    except ClientError as e:
        logger.error(f"Failed to delete {key} from {bucket_name}: {e}")
        return False
    except Exception as e:
        logger.exception(f"Unexpected error deleting {key} from {bucket_name}: {e}")
        return False
