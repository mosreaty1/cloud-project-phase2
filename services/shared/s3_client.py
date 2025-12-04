"""
S3 Client Utility
Provides standardized S3 operations for all services
"""
import logging
import boto3
from botocore.exceptions import ClientError
from typing import Optional, BinaryIO
import os

logger = logging.getLogger(__name__)


class S3Client:
    """S3 client with service-specific bucket isolation"""

    def __init__(self, bucket_name: str, region: str = 'us-east-1'):
        self.bucket_name = bucket_name
        self.region = region
        self.s3_client = boto3.client('s3', region_name=region)
        self.s3_resource = boto3.resource('s3', region_name=region)
        self._ensure_bucket_exists()

    def _ensure_bucket_exists(self):
        """Create bucket if it doesn't exist"""
        try:
            self.s3_client.head_bucket(Bucket=self.bucket_name)
            logger.info(f"Bucket {self.bucket_name} exists")
        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == '404':
                try:
                    if self.region == 'us-east-1':
                        self.s3_client.create_bucket(Bucket=self.bucket_name)
                    else:
                        self.s3_client.create_bucket(
                            Bucket=self.bucket_name,
                            CreateBucketConfiguration={'LocationConstraint': self.region}
                        )

                    # Enable versioning
                    self.s3_client.put_bucket_versioning(
                        Bucket=self.bucket_name,
                        VersioningConfiguration={'Status': 'Enabled'}
                    )

                    # Enable encryption
                    self.s3_client.put_bucket_encryption(
                        Bucket=self.bucket_name,
                        ServerSideEncryptionConfiguration={
                            'Rules': [{'ApplyServerSideEncryptionByDefault': {'SSEAlgorithm': 'AES256'}}]
                        }
                    )

                    logger.info(f"Created bucket {self.bucket_name}")
                except ClientError as create_error:
                    logger.error(f"Failed to create bucket: {str(create_error)}")
                    raise

    def upload_file(
        self,
        file_data: BinaryIO,
        s3_key: str,
        metadata: Optional[dict] = None,
        content_type: Optional[str] = None
    ) -> str:
        """
        Upload a file to S3

        Args:
            file_data: File binary data
            s3_key: S3 object key
            metadata: Optional metadata dict
            content_type: Optional content type

        Returns:
            S3 URI of uploaded file
        """
        try:
            extra_args = {}
            if metadata:
                extra_args['Metadata'] = metadata
            if content_type:
                extra_args['ContentType'] = content_type

            self.s3_client.upload_fileobj(
                file_data,
                self.bucket_name,
                s3_key,
                ExtraArgs=extra_args
            )

            s3_uri = f"s3://{self.bucket_name}/{s3_key}"
            logger.info(f"Uploaded file to {s3_uri}")
            return s3_uri

        except ClientError as e:
            logger.error(f"Failed to upload file: {str(e)}")
            raise

    def download_file(self, s3_key: str, local_path: str) -> str:
        """
        Download a file from S3

        Args:
            s3_key: S3 object key
            local_path: Local file path to save

        Returns:
            Local file path
        """
        try:
            self.s3_client.download_file(self.bucket_name, s3_key, local_path)
            logger.info(f"Downloaded {s3_key} to {local_path}")
            return local_path
        except ClientError as e:
            logger.error(f"Failed to download file: {str(e)}")
            raise

    def get_file_content(self, s3_key: str) -> bytes:
        """
        Get file content as bytes

        Args:
            s3_key: S3 object key

        Returns:
            File content as bytes
        """
        try:
            response = self.s3_client.get_object(Bucket=self.bucket_name, Key=s3_key)
            return response['Body'].read()
        except ClientError as e:
            logger.error(f"Failed to get file content: {str(e)}")
            raise

    def delete_file(self, s3_key: str):
        """
        Delete a file from S3

        Args:
            s3_key: S3 object key
        """
        try:
            self.s3_client.delete_object(Bucket=self.bucket_name, Key=s3_key)
            logger.info(f"Deleted {s3_key} from S3")
        except ClientError as e:
            logger.error(f"Failed to delete file: {str(e)}")
            raise

    def list_files(self, prefix: str = '') -> list:
        """
        List files in bucket with optional prefix

        Args:
            prefix: Optional prefix to filter files

        Returns:
            List of file keys
        """
        try:
            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket_name,
                Prefix=prefix
            )

            if 'Contents' not in response:
                return []

            return [obj['Key'] for obj in response['Contents']]
        except ClientError as e:
            logger.error(f"Failed to list files: {str(e)}")
            raise

    def generate_presigned_url(
        self,
        s3_key: str,
        expiration: int = 3600,
        http_method: str = 'get_object'
    ) -> str:
        """
        Generate a presigned URL for temporary access

        Args:
            s3_key: S3 object key
            expiration: URL expiration in seconds
            http_method: HTTP method (get_object or put_object)

        Returns:
            Presigned URL
        """
        try:
            url = self.s3_client.generate_presigned_url(
                http_method,
                Params={'Bucket': self.bucket_name, 'Key': s3_key},
                ExpiresIn=expiration
            )
            return url
        except ClientError as e:
            logger.error(f"Failed to generate presigned URL: {str(e)}")
            raise

    def get_file_metadata(self, s3_key: str) -> dict:
        """
        Get file metadata

        Args:
            s3_key: S3 object key

        Returns:
            Metadata dictionary
        """
        try:
            response = self.s3_client.head_object(Bucket=self.bucket_name, Key=s3_key)
            return {
                'size': response['ContentLength'],
                'last_modified': response['LastModified'],
                'content_type': response.get('ContentType'),
                'metadata': response.get('Metadata', {})
            }
        except ClientError as e:
            logger.error(f"Failed to get file metadata: {str(e)}")
            raise
