import boto3
from botocore.exceptions import ClientError
from logger import enhanced_logger
import os

s3_client = boto3.client("s3")

def check_bucket_exists(bucket_name: str) -> bool:
    try:
        s3_client.head_bucket(Bucket=bucket_name)
        enhanced_logger.debug(f"S3 bucket '{bucket_name}' exists.")
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] == "404":
            enhanced_logger.warning(f"S3 bucket '{bucket_name}' does not exist.")
            return False
        else:
            enhanced_logger.exception(f"Error checking for S3 bucket '{bucket_name}'.")
            raise

def upload_file_to_s3(file_obj, bucket: str, key: str):
    try:
        s3_client.upload_fileobj(file_obj, bucket, key)
        enhanced_logger.info(f"File uploaded to S3: s3://{bucket}/{key}")
    except ClientError as e:
        enhanced_logger.exception("Failed to upload file to S3.", exc_info=e)
        raise

def generate_presigned_url(bucket: str, key: str, expiration: int = 3600) -> str:
    try:
        response = s3_client.generate_presigned_url(
            'get_object',
            Params={'Bucket': bucket, 'Key': key},
            ExpiresIn=expiration
        )
        return response
    except ClientError as e:
        enhanced_logger.exception("Failed to generate presigned URL.", exc_info=e)
        return ""