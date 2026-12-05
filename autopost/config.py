"""환경변수 설정. GitHub Actions의 Secrets로 넣는다."""
import json
import os
from dataclasses import dataclass


def _req(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise RuntimeError(f"환경변수 {name} 가 비어 있습니다.")
    return v


@dataclass(frozen=True)
class Config:
    # 인스타그램
    ig_access_token: str
    ig_user_id: str
    graph_version: str
    graph_host: str
    # 구글 드라이브
    drive_queue_folder_id: str
    google_sa_info: dict
    # 사진을 공개 주소로 잠깐 올려두는 곳: github(공개 저장소 media 브랜치) 또는 r2
    storage: str
    github_repo: str
    # Cloudflare R2
    r2_account_id: str
    r2_access_key: str
    r2_secret_key: str
    r2_bucket: str
    r2_public_base: str
    # 기타
    fit_mode: str  # crop | pad
    dry_run: bool

    @classmethod
    def from_env(cls) -> "Config":
        storage = os.environ.get("STORAGE", "github")
        r2 = _req if storage == "r2" else (lambda n: os.environ.get(n, ""))
        return cls(
            ig_access_token=_req("IG_ACCESS_TOKEN"),
            ig_user_id=_req("IG_USER_ID"),
            graph_version=os.environ.get("IG_GRAPH_VERSION", "v27.0"),
            graph_host=os.environ.get("IG_GRAPH_HOST", "graph.instagram.com"),
            drive_queue_folder_id=_req("DRIVE_QUEUE_FOLDER_ID"),
            google_sa_info=json.loads(_req("GOOGLE_SA_JSON")),
            storage=storage,
            github_repo=os.environ.get("GITHUB_REPOSITORY", ""),
            r2_account_id=r2("R2_ACCOUNT_ID"),
            r2_access_key=r2("R2_ACCESS_KEY_ID"),
            r2_secret_key=r2("R2_SECRET_ACCESS_KEY"),
            r2_bucket=r2("R2_BUCKET"),
            r2_public_base=r2("R2_PUBLIC_BASE_URL").rstrip("/"),
            fit_mode=os.environ.get("FIT_MODE", "crop"),
            dry_run=os.environ.get("DRY_RUN", "0") == "1",
        )
