from collections.abc import Mapping

import boto3
from botocore.config import Config

from .config import required, service_url


def create_storage_client(settings: Mapping[str, str]):
    return boto3.client(
        "s3",
        endpoint_url=service_url(settings, "AWS_ENDPOINT_URL_S3"),
        region_name=required(settings, "AWS_REGION"),
        aws_access_key_id=required(settings, "AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=required(settings, "AWS_SECRET_ACCESS_KEY"),
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=3,
            read_timeout=10,
            retries={"total_max_attempts": 2},
        ),
    )
