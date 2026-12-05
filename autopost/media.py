"""사진을 인스타가 받는 형식으로 맞춘다.

공식 조건: JPEG만 가능, 피드 사진 비율 4:5 ~ 1.91:1.
캐러셀은 첫 장 비율로 나머지가 잘리므로 모든 장을 같은 비율로 맞춘다.
"""
import io

from PIL import Image, ImageOps

try:  # 아이폰 HEIC 대응
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover
    pass

MIN_RATIO = 4 / 5      # 세로로 가장 긴 비율 (가로/세로)
MAX_RATIO = 1.91       # 가로로 가장 긴 비율
MAX_WIDTH = 1440
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}
VIDEO_EXT = {".mp4", ".mov"}


def clamp_ratio(r: float) -> float:
    return min(max(r, MIN_RATIO), MAX_RATIO)


def target_ratio(first_image_bytes: bytes) -> float:
    with Image.open(io.BytesIO(first_image_bytes)) as im:
        im = ImageOps.exif_transpose(im)
        return clamp_ratio(im.width / im.height)


def to_instagram_jpeg(data: bytes, ratio: float, fit_mode: str = "crop") -> bytes:
    with Image.open(io.BytesIO(data)) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        w, h = im.size
        if abs(w / h - ratio) > 0.005:
            if fit_mode == "pad":
                # 잘라내지 않고 흰 여백을 붙인다 (옷 끝단이 잘리면 안 될 때)
                if w / h > ratio:
                    new_w, new_h = w, round(w / ratio)
                else:
                    new_w, new_h = round(h * ratio), h
                canvas = Image.new("RGB", (new_w, new_h), (255, 255, 255))
                canvas.paste(im, ((new_w - w) // 2, (new_h - h) // 2))
                im = canvas
            else:
                # 가운데 기준으로 잘라낸다
                size = (min(w, round(h * ratio)), min(h, round(w / ratio)))
                im = ImageOps.fit(im, size, method=Image.LANCZOS, centering=(0.5, 0.5))
        if im.width > MAX_WIDTH:
            im = im.resize((MAX_WIDTH, round(MAX_WIDTH * im.height / im.width)), Image.LANCZOS)
        out = io.BytesIO()
        im.save(out, "JPEG", quality=90, optimize=True, progressive=True)
        return out.getvalue()
