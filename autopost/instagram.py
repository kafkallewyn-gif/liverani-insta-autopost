"""Instagram API with Instagram Login (graph.instagram.com) 게시 기능.

공식 흐름: 컨테이너 생성 → 상태가 FINISHED 될 때까지 확인 → media_publish.
한도: 24시간 동안 API 게시 100건 (캐러셀은 1건).
"""
import time

import requests


class InstagramError(RuntimeError):
    pass


class Instagram:
    def __init__(self, token: str, ig_user_id: str, version: str = "v27.0", session=None,
                 host: str = "graph.instagram.com"):
        self.token = token
        self.ig = ig_user_id
        self.base = f"https://{host}/{version}"
        self.http = session or requests.Session()

    # ---- 저수준 ----
    def _call(self, method: str, path: str, **params) -> dict:
        params["access_token"] = self.token
        r = self.http.request(method, f"{self.base}/{path}", params=params if method == "GET" else None,
                              data=params if method == "POST" else None, timeout=60)
        try:
            body = r.json()
        except ValueError:
            body = {"raw": r.text[:500]}
        if r.status_code >= 400 or "error" in body:
            err = body.get("error", body)
            # 토큰이 응답에 섞여 나오지 않도록 메시지만 남긴다
            raise InstagramError(f"{path} 실패 ({r.status_code}): {err.get('message', err)}")
        return body

    def wait_ready(self, container_id: str, timeout_s: int = 600, every_s: int = 10) -> None:
        deadline = time.monotonic() + timeout_s
        while True:
            st = self._call("GET", container_id, fields="status_code,status").get("status_code")
            if st in ("FINISHED", "PUBLISHED"):
                return
            if st in ("ERROR", "EXPIRED"):
                raise InstagramError(f"컨테이너 {container_id} 상태 {st}")
            if time.monotonic() > deadline:
                raise InstagramError(f"컨테이너 {container_id} 처리 시간 초과 (마지막 상태 {st})")
            time.sleep(every_s)

    # ---- 고수준 ----
    def quota_left(self) -> int | None:
        try:
            d = self._call("GET", f"{self.ig}/content_publishing_limit", fields="quota_usage,config")
            row = d["data"][0]
            return row["config"]["quota_total"] - row["quota_usage"]
        except Exception:
            return None  # 한도 조회 실패는 게시를 막지 않는다

    def publish_images(self, image_urls: list[str], caption: str, alt_texts: list[str] | None = None) -> str:
        if not 1 <= len(image_urls) <= 20:
            raise InstagramError(f"사진은 1~20장이어야 합니다 (현재 {len(image_urls)}장).")
        alt_texts = alt_texts or [None] * len(image_urls)
        if len(image_urls) == 1:
            p = {"image_url": image_urls[0], "caption": caption}
            if alt_texts[0]:
                p["alt_text"] = alt_texts[0]
            cid = self._call("POST", f"{self.ig}/media", **p)["id"]
        else:
            children = []
            for url, alt in zip(image_urls, alt_texts):
                p = {"image_url": url, "is_carousel_item": "true"}
                if alt:
                    p["alt_text"] = alt
                children.append(self._call("POST", f"{self.ig}/media", **p)["id"])
            for c in children:
                self.wait_ready(c, timeout_s=300, every_s=5)
            cid = self._call("POST", f"{self.ig}/media", media_type="CAROUSEL",
                             children=",".join(children), caption=caption)["id"]
        self.wait_ready(cid, timeout_s=300, every_s=5)
        return self._publish(cid)

    def publish_reel(self, video_url: str, caption: str, cover_url: str | None = None) -> str:
        p = {"media_type": "REELS", "video_url": video_url, "caption": caption, "share_to_feed": "true"}
        if cover_url:
            p["cover_url"] = cover_url
        cid = self._call("POST", f"{self.ig}/media", **p)["id"]
        self.wait_ready(cid, timeout_s=900, every_s=15)
        return self._publish(cid)

    def _publish(self, container_id: str) -> str:
        media_id = self._call("POST", f"{self.ig}/media_publish", creation_id=container_id)["id"]
        return media_id

    def permalink(self, media_id: str) -> str:
        try:
            return self._call("GET", media_id, fields="permalink").get("permalink", "")
        except InstagramError:
            return ""
