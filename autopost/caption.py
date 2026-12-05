"""캡션 검사: 리베라니 규칙(해시태그 최대 5개) + 인스타 제한(2,200자)."""
import re

MAX_HASHTAGS = 5
MAX_CAPTION_LEN = 2200
_HASHTAG = re.compile(r"(?<![\w&])#[^\s#]+")


class CaptionError(ValueError):
    pass


def hashtags(text: str) -> list[str]:
    return _HASHTAG.findall(text)


def validate(text: str) -> str:
    text = text.replace("\r\n", "\n").strip()
    if not text:
        raise CaptionError("캡션이 비어 있습니다.")
    if len(text) > MAX_CAPTION_LEN:
        raise CaptionError(f"캡션이 {len(text)}자입니다. {MAX_CAPTION_LEN}자 이하로 줄여주세요.")
    tags = hashtags(text)
    if len(tags) > MAX_HASHTAGS:
        raise CaptionError(f"해시태그가 {len(tags)}개입니다. 최대 {MAX_HASHTAGS}개: {' '.join(tags)}")
    return text
