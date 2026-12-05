"""한 번 실행할 때 예약 시각이 지난 게시물을 최대 MAX_PER_RUN 개 올린다."""
import os
import sys
import uuid
from datetime import datetime
from pathlib import PurePosixPath

from . import caption as cap
from . import media
from .config import Config
from .drive import KST, Drive, PostFolder
from .instagram import Instagram
from .storage import GitBranchBucket, PublicBucket

MAX_PER_RUN = int(os.environ.get("MAX_PER_RUN", "1"))
CAPTION_NAMES = {"캡션", "caption"}


def split_files(post: PostFolder):
    images, videos, caption_file = [], [], None
    for f in post.files:
        stem = PurePosixPath(f.name).stem.strip().lower()
        ext = PurePosixPath(f.name).suffix.lower()
        if stem in CAPTION_NAMES and (ext == ".txt" or f.mime == "application/vnd.google-apps.document"):
            caption_file = f
        elif ext in media.IMAGE_EXT or f.mime.startswith("image/"):
            images.append(f)
        elif ext in media.VIDEO_EXT or f.mime.startswith("video/"):
            videos.append(f)
    return images, videos, caption_file


def process(post: PostFolder, drive: Drive, ig: Instagram, bucket: PublicBucket, cfg: Config) -> str:
    images, videos, caption_file = split_files(post)
    if caption_file is None:
        raise ValueError("캡션 파일(캡션.txt 또는 구글 문서 '캡션')이 없습니다.")
    text = cap.validate(drive.download(caption_file).decode("utf-8-sig"))
    if not images and not videos:
        raise ValueError("사진이나 영상이 없습니다.")

    prefix = f"posts/{uuid.uuid4().hex}"
    try:
        if videos:
            v = videos[0]
            ext = PurePosixPath(v.name).suffix.lower() or ".mp4"
            ctype = "video/quicktime" if ext == ".mov" else "video/mp4"
            video_url = bucket.put(f"{prefix}/reel{ext}", drive.download(v), ctype)
            cover_url = None
            if images:  # 사진이 같이 있으면 첫 장을 커버로
                raw = drive.download(images[0])
                jpg = media.to_instagram_jpeg(raw, media.target_ratio(raw), cfg.fit_mode)
                cover_url = bucket.put(f"{prefix}/cover.jpg", jpg, "image/jpeg")
            bucket.flush()
            if cfg.dry_run:
                return f"(시험 실행) 릴스 준비 완료: {video_url}"
            media_id = ig.publish_reel(video_url, text, cover_url)
        else:
            raws = [drive.download(f) for f in images[:20]]
            ratio = media.target_ratio(raws[0])
            urls = []
            for i, raw in enumerate(raws, 1):
                jpg = media.to_instagram_jpeg(raw, ratio, cfg.fit_mode)
                urls.append(bucket.put(f"{prefix}/{i:02d}.jpg", jpg, "image/jpeg"))
            bucket.flush()
            if cfg.dry_run:
                return f"(시험 실행) 사진 {len(urls)}장 준비 완료, 첫 장: {urls[0]}"
            media_id = ig.publish_images(urls, text)
        return ig.permalink(media_id) or f"media_id={media_id}"
    finally:
        if not cfg.dry_run:
            bucket.delete_prefix(prefix + "/")
        else:
            print("시험 실행이라 올린 사진을 지우지 않았습니다. 주소로 확인해 보세요.")


def main() -> int:
    cfg = Config.from_env()
    drive = Drive(cfg.google_sa_info)
    ig = Instagram(cfg.ig_access_token, cfg.ig_user_id, cfg.graph_version, host=cfg.graph_host)
    if cfg.storage == "r2":
        bucket = PublicBucket(cfg.r2_account_id, cfg.r2_access_key, cfg.r2_secret_key,
                              cfg.r2_bucket, cfg.r2_public_base)
    else:
        bucket = GitBranchBucket(cfg.github_repo)

    now = datetime.now(KST)
    posts = drive.pending_posts(cfg.drive_queue_folder_id, now)
    if not posts:
        print("올릴 게시물이 없습니다.")
        return 0

    left = ig.quota_left()
    if left is not None and left <= 0:
        print("24시간 게시 한도를 다 썼습니다. 다음 실행 때 다시 시도합니다.")
        return 0

    failed = 0
    for post in posts[:MAX_PER_RUN]:
        print(f"게시 시작: {post.name}")
        if not cfg.dry_run:
            drive.mark(post, "[진행중]")  # 중복 게시 방지
        try:
            link = process(post, drive, ig, bucket, cfg)
        except Exception as e:  # noqa: BLE001
            failed += 1
            msg = f"{datetime.now(KST):%Y-%m-%d %H:%M} 실패: {e}"
            print(msg, file=sys.stderr)
            if not cfg.dry_run:
                drive.mark(post, "[오류]", msg)
            continue
        print(f"완료: {link}")
        if not cfg.dry_run:
            drive.mark(post, "[완료]", f"{datetime.now(KST):%Y-%m-%d %H:%M} 게시\n{link}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
