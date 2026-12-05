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

    def flush(self) -> None:
        pass

    def delete_prefix(self, prefix: str) -> None:
        res = self.s3.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
        keys = [{"Key": o["Key"]} for o in res.get("Contents", [])]
        if keys:
            self.s3.delete_objects(Bucket=self.bucket, Delete={"Objects": keys})


class GitBranchBucket:
    """공개 저장소의 'media' 브랜치에 사진을 잠깐 올리고 raw 주소를 돌려준다.
    GitHub Actions 안에서만 쓴다 (기본 GITHUB_TOKEN으로 push)."""

    def __init__(self, repo: str, branch: str = "media", workdir: str = "/tmp/media"):
        import subprocess

        self.sh = lambda *a: subprocess.run(a, cwd=workdir, check=True, capture_output=True, text=True)
        self.repo, self.branch, self.dir = repo, branch, workdir
        self.public_base = f"https://raw.githubusercontent.com/{repo}/{branch}"
        import os

        os.makedirs(workdir, exist_ok=True)
        token = os.environ["GITHUB_TOKEN"]
        url = f"https://x-access-token:{token}@github.com/{repo}.git"
        self.sh("git", "init", "-q")
        self.sh("git", "config", "user.name", "liverani-bot")
        self.sh("git", "config", "user.email", "bot@users.noreply.github.com")
        self.sh("git", "remote", "add", "origin", url)
        try:
            self.sh("git", "fetch", "-q", "--depth", "1", "origin", branch)
            self.sh("git", "checkout", "-q", "-B", branch, f"origin/{branch}")
        except Exception:
            self.sh("git", "checkout", "-q", "--orphan", branch)
        self._pending = []

    def put(self, key: str, data: bytes, content_type: str) -> str:
        import os

        path = os.path.join(self.dir, key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        self._pending.append(key)
        return f"{self.public_base}/{key}"

    def flush(self) -> None:
        """put 한 파일을 실제로 올린다. 인스타 요청 전에 한 번 호출."""
        if not self._pending:
            return
        self.sh("git", "add", "-A")
        self.sh("git", "commit", "-q", "-m", "임시 업로드")
        self.sh("git", "push", "-q", "origin", f"HEAD:{self.branch}")
        self._pending = []
        import time

        time.sleep(5)  # raw 주소에 반영될 시간

    def delete_prefix(self, prefix: str) -> None:
        import os
        import shutil

        target = os.path.join(self.dir, prefix.rstrip("/"))
        if os.path.exists(target):
            shutil.rmtree(target)
            self.sh("git", "add", "-A")
            self.sh("git", "commit", "-q", "-m", "임시 파일 삭제")
            self.sh("git", "push", "-q", "origin", f"HEAD:{self.branch}")
