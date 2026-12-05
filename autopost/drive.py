"""구글 드라이브 '게시대기' 폴더 읽기.

구조:
  인스타_게시대기/
    2026-12-08 2000 상품명/      ← 폴더 하나 = 게시물 하나 (앞 13자리가 예약 시각, KST)
      01.jpg 02.jpg ...          ← 파일 이름 순서대로 캐러셀
      캡션.txt (또는 구글 문서 '캡션')
      릴스.mp4                   ← 영상이 있으면 릴스로 올림 (사진은 무시)
게시가 끝나면 폴더 이름 앞에 [완료]/[오류]/[진행중] 을 붙인다.
"""
import io
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

KST = timezone(timedelta(hours=9))
SCOPES = ["https://www.googleapis.com/auth/drive"]
_SCHEDULE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})\s+(\d{2})(\d{2})\b")
DONE_PREFIXES = ("[완료]", "[오류]", "[진행중]")


@dataclass
class DriveFile:
    id: str
    name: str
    mime: str


@dataclass
class PostFolder:
    id: str
    name: str
    scheduled_at: datetime | None
    files: list[DriveFile] = field(default_factory=list)


def parse_schedule(name: str) -> datetime | None:
    m = _SCHEDULE.match(name)
    if not m:
        return None
    y, mo, d, hh, mm = map(int, m.groups())
    return datetime(y, mo, d, hh, mm, tzinfo=KST)


class Drive:
    def __init__(self, sa_info: dict):
        creds = service_account.Credentials.from_service_account_info(sa_info, scopes=SCOPES)
        self.svc = build("drive", "v3", credentials=creds, cache_discovery=False)

    def _list(self, parent_id: str, extra_q: str = "") -> list[dict]:
        q = f"'{parent_id}' in parents and trashed = false {extra_q}"
        items, token = [], None
        while True:
            res = self.svc.files().list(
                q=q, fields="nextPageToken, files(id, name, mimeType)",
                pageSize=200, pageToken=token,
                supportsAllDrives=True, includeItemsFromAllDrives=True,
            ).execute()
            items += res.get("files", [])
            token = res.get("nextPageToken")
            if not token:
                return items

    def pending_posts(self, queue_folder_id: str, now: datetime) -> list[PostFolder]:
        folders = self._list(queue_folder_id, "and mimeType = 'application/vnd.google-apps.folder'")
        posts = []
        for f in folders:
            if f["name"].startswith(DONE_PREFIXES):
                continue
            when = parse_schedule(f["name"])
            if when and when > now:
                continue  # 아직 예약 시각 전
            files = [DriveFile(x["id"], x["name"], x["mimeType"]) for x in self._list(f["id"])]
            files.sort(key=lambda x: x.name)
            posts.append(PostFolder(f["id"], f["name"], when, files))
        # 예약 시각이 빠른 것부터, 시각 없는 것은 맨 뒤
        posts.sort(key=lambda p: (p.scheduled_at is None, p.scheduled_at or now, p.name))
        return posts

    def download(self, file: DriveFile) -> bytes:
        if file.mime == "application/vnd.google-apps.document":
            req = self.svc.files().export_media(fileId=file.id, mimeType="text/plain")
        else:
            req = self.svc.files().get_media(fileId=file.id, supportsAllDrives=True)
        buf = io.BytesIO()
        dl = MediaIoBaseDownload(buf, req)
        done = False
        while not done:
            _, done = dl.next_chunk()
        return buf.getvalue()

    def mark(self, folder: PostFolder, prefix: str, note: str = "") -> None:
        base = folder.name
        for p in DONE_PREFIXES:
            if base.startswith(p):
                base = base[len(p):].lstrip()
        body = {"name": f"{prefix} {base}"}
        if note:
            body["description"] = note[:3000]
        self.svc.files().update(fileId=folder.id, body=body, supportsAllDrives=True).execute()
        folder.name = body["name"]
