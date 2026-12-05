"""Cloudflare R2: 인스타 서버가 가져갈 수 있도록 파일을 잠깐 공개 주소에 올린다.
게시가 끝나면 지운다 (무료 용량 10GB 안에서 계속 0에 가깝게 유지)."""
import boto3


class PublicBucket:
    def __init__(self, account_id, access_key, secret_key, bucket, public_base):
        self.s3 = boto3.client(
            "s3",
            endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="auto",
        )
        self.bucket = bucket
        self.public_base = public_base

    def put(self, key: str, data: bytes, content_type: str) -> str:
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        return f"{self.public_base}/{key}"

    def delete_prefix(self, prefix: str) -> None:
        res = self.s3.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
        keys = [{"Key": o["Key"]} for o in res.get("Contents", [])]
        if keys:
            self.s3.delete_objects(Bucket=self.bucket, Delete={"Objects": keys})
