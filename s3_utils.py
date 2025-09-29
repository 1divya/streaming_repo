import boto3
import os
from botocore.client import Config
from urllib.parse import urljoin

AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
S3_BUCKET = os.environ.get("S3_BUCKET", "my-video-bucket")
AWS_CLIENT = boto3.client("s3", region_name=AWS_REGION, config=Config(signature_version="s3v4"))


def create_multipart_key(prefix: str, filename: str) -> str:
    from datetime import datetime
    ts = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
    return f"{prefix.rstrip('/')}/{ts}-{filename}"


def initiate_multipart_upload(key: str, content_type: str = "video/mp4"):
    resp = AWS_CLIENT.create_multipart_upload(Bucket=S3_BUCKET, Key=key, ContentType=content_type)
    return resp["UploadId"]


def generate_presigned_part_urls(key: str, upload_id: str, parts: int, expires_in: int = 3600):
    urls = []
    for part_number in range(1, parts + 1):
        params = {"Bucket": S3_BUCKET, "Key": key, "UploadId": upload_id, "PartNumber": part_number}
        url = AWS_CLIENT.generate_presigned_url("upload_part", Params=params, ExpiresIn=expires_in)
        urls.append(url)
    return urls


def complete_multipart_upload(key: str, upload_id: str, parts: list):
    # parts should be [{'PartNumber': n, 'ETag': 'etagvalue'}, ...]
    resp = AWS_CLIENT.complete_multipart_upload(
        Bucket=S3_BUCKET,
        Key=key,
        UploadId=upload_id,
        MultipartUpload={"Parts": parts},
    )
    return resp


def abort_multipart_upload(key: str, upload_id: str):
    return AWS_CLIENT.abort_multipart_upload(Bucket=S3_BUCKET, Key=key, UploadId=upload_id)


def presign_get_object(key: str, expires_in: int = 3600):
    return AWS_CLIENT.generate_presigned_url("get_object", Params={"Bucket": S3_BUCKET, "Key": key}, ExpiresIn=expires_in)


def upload_fileobj_to_s3(fileobj, key: str, extra_args=None):
    extra_args = extra_args or {}
    return AWS_CLIENT.upload_fileobj(fileobj, S3_BUCKET, key, ExtraArgs=extra_args)

