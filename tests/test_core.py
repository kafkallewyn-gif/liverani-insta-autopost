import io
from datetime import datetime

import pytest
from PIL import Image

from autopost import caption as cap
from autopost import media
from autopost.drive import KST, parse_schedule
from autopost.instagram import Instagram, InstagramError


def _img(w, h):
    b = io.BytesIO()
    Image.new("RGB", (w, h), (200, 50, 50)).save(b, "PNG")
    return b.getvalue()


def test_hashtag_limit():
    assert cap.validate("좋은 자켓\n#빈티지 #전포동 #리베라니").startswith("좋은")
    with pytest.raises(cap.CaptionError):
        cap.validate("x " + " ".join(f"#t{i}" for i in range(6)))


def test_caption_length():
    with pytest.raises(cap.CaptionError):
        cap.validate("가" * 2201)


@pytest.mark.parametrize("w,h,expected", [(3000, 4000, 0.8), (4000, 3000, 4 / 3), (1000, 3000, 0.8), (4000, 1000, 1.91)])
def test_ratio_and_jpeg(w, h, expected):
    raw = _img(w, h)
    r = media.target_ratio(raw)
    assert abs(r - expected) < 0.01
    for mode in ("crop", "pad"):
        out = media.to_instagram_jpeg(raw, r, mode)
        im = Image.open(io.BytesIO(out))
        assert im.format == "JPEG"
        assert im.width <= 1440
        assert abs(im.width / im.height - r) < 0.01


def test_schedule():
    assert parse_schedule("2026-12-08 2000 알든 코도반") == datetime(2026, 12, 8, 20, 0, tzinfo=KST)
    assert parse_schedule("알든 코도반") is None


class FakeResp:
    def __init__(self, body, code=200):
        self._b, self.status_code, self.text = body, code, ""
    def json(self):
        return self._b


class FakeSession:
    def __init__(self):
        self.calls, self.n = [], 0
    def request(self, method, url, params=None, data=None, timeout=None):
        self.calls.append((method, url.split("/v27.0/")[1], data or params))
        p = data or params
        if url.endswith("/media") and method == "POST":
            self.n += 1
            return FakeResp({"id": f"c{self.n}"})
        if url.endswith("/media_publish"):
            return FakeResp({"id": "m1"})
        if p.get("fields", "").startswith("status_code"):
            return FakeResp({"status_code": "FINISHED"})
        return FakeResp({"error": {"message": "nope"}}, 400)


def test_carousel_flow():
    s = FakeSession()
    ig = Instagram("TOKEN", "123", session=s)
    assert ig.publish_images(["u1", "u2", "u3"], "캡션") == "m1"
    posts = [c for c in s.calls if c[0] == "POST"]
    assert [c[2].get("is_carousel_item") for c in posts[:3]] == ["true"] * 3
    assert posts[3][2]["media_type"] == "CAROUSEL" and posts[3][2]["children"] == "c1,c2,c3"
    assert posts[4][1] == "123/media_publish" and posts[4][2]["creation_id"] == "c4"


def test_error_hides_token():
    ig = Instagram("SECRET_TOKEN", "123", session=FakeSession())
    with pytest.raises(InstagramError) as e:
        ig._call("GET", "unknown")
    assert "SECRET_TOKEN" not in str(e.value)
