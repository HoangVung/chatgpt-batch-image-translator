"""Recognize image generation limits in the current turn and browser notices."""
import html
import re
import unicodedata


IMAGE_QUOTA_MARKERS = (
    "Bạn đã hết lượt tạo hình ảnh",
    "Bạn hiện đã hết lượt tạo ảnh",
    "Bạn đã hết lượt tạo ảnh",
    "Bạn đã đạt giới hạn yêu cầu tạo ảnh",
    "Bạn đã đạt đến giới hạn tạo ảnh",
    "Bạn đã đạt giới hạn tạo ảnh",
    "Bạn đã dùng hết lượt tạo ảnh",
    "Bạn đã hết hạn mức tạo ảnh",
    "Bạn đã chạm giới hạn tạo ảnh",
    "đã hết lượt tạo hình ảnh",
    "đã hết lượt tạo ảnh",
    "hết lượt tạo hình ảnh",
    "hết lượt tạo ảnh",
    "đạt giới hạn yêu cầu tạo ảnh",
    "đạt giới hạn tạo ảnh",
    "giới hạn yêu cầu tạo ảnh",
    "hạn mức tạo ảnh",
    "hit the Business plan limit for image",
    "hit the Plus plan limit for image",
    "hit the Team plan limit for image",
    "hit the Enterprise plan limit for image",
    "hit the Pro plan limit for image",
    "hit the Free plan limit for image",
    "hit the plan limit for image",
    "hit your plan limit for image",
    "plan limit for image generations requests",
    "plan limit for image generation requests",
    "limit for image generations requests",
    "limit for image generation requests",
    "limit for image generations",
    "limit for image generation",
    "image generation limit",
    "image generations limit",
    "You've run out of image generations",
    "You have run out of image generations",
    "run out of image generations",
    "run out of image generation",
    "You've reached the image generation limit",
    "You have reached the image generation limit",
    "You've reached your image generation limit",
    "You have reached your image generation limit",
    "You've reached the image generations limit",
    "You have reached the image generations limit",
    "You've reached your image generations limit",
    "You have reached your image generations limit",
    "reached the image generation limit",
    "reached the image generations limit",
    "reached your image generation limit",
    "reached your image generations limit",
    "reached the limit for image generation",
    "reached the limit for image generations",
    "reached your limit for image generation",
    "reached your limit for image generations",
    "hit the image generation limit",
    "hit your image generation limit",
    "hit the image generations limit",
    "hit your image generations limit",
    "hit the limit for image generation",
    "hit the limit for image generations",
    "hit your limit for image generation",
    "hit your limit for image generations",
)

IMAGE_QUOTA_PATTERNS = (
    re.compile(
        r"\b(?:not enough|insufficient) usage(?: available)?(?: (?:on|in|for) your (?:current )?plan)? "
        r"to (?:create|generate) images?\b", re.I,
    ),
    re.compile(
        r"\b(?:không (?:còn |có )?đủ|chưa đủ) (?:hạn mức|lượt|mức|dung lượng|lưu lượng|quota)"
        r"(?: sử dụng)?(?: khả dụng)?(?: (?:trên|trong|cho) gói(?: hiện tại)?(?: của bạn)?)?"
        r"(?: để)? tạo (?:hình )?ảnh\b", re.I,
    ),
    re.compile(r"(?:hit|reached|exceeded)\s+(?:(?:the|your)\s+)?(?:daily\s+)?limit\s+(?:for|on)\s+(?:creating|generating)\s+images?\b", re.I),
    re.compile(r"(?:đạt|chạm|vượt)(?:\s+đến)?\s+giới hạn (?:yêu cầu )?tạo hình ảnh", re.I),
    re.compile(r"(?:đã )?(?:hết|dùng hết) (?:hạn mức|lượt) tạo hình ảnh", re.I),
    re.compile(r"(?:hit|reached|exceeded)\s+(?:the\s+|your\s+)?(?:\w+\s+)?plan\s+limit\s+for\s+image", re.IGNORECASE),
    re.compile(r"(?:hit|reached|exceeded|at)\s+(?:the\s+|your\s+)?limit\s+for\s+image\s+generation", re.IGNORECASE),
    re.compile(r"limit\s+for\s+image\s+generation", re.IGNORECASE),
    re.compile(r"image\s+generations?\s+limit", re.IGNORECASE),
    re.compile(r"run\s+out\s+of\s+image\s+generation", re.IGNORECASE),
    re.compile(r"(?:bạn\s+)?(?:hiện\s+đã|đã)\s+hết\s+lượt\s+tạo\s+(?:hình\s+)?ảnh", re.IGNORECASE),
    re.compile(r"(?:bạn\s+)?(?:đã\s+)?(?:đạt|chạm)(?:\s+đến)?\s+giới\s+hạn\s+(?:yêu\s+cầu\s+)?tạo\s+ảnh", re.IGNORECASE),
    re.compile(r"(?:bạn\s+)?đã\s+dùng\s+hết\s+lượt\s+tạo\s+ảnh", re.IGNORECASE),
    re.compile(r"(?:bạn\s+)?(?:đã\s+)?hết\s+hạn\s+mức\s+tạo\s+ảnh", re.IGNORECASE),
)


def normalize_notice_text(value):
    """Normalize visible ChatGPT text while preserving Vietnamese accents."""
    text = html.unescape(str(value or ""))
    text = unicodedata.normalize("NFC", text).replace("\u00a0", " ")
    return " ".join(text.split()).casefold().replace("’", "'")


def browser_offset_minutes(page):
    """ChatGPT displays clock times in the browser's local timezone."""
    try:
        return page.evaluate("() => -new Date().getTimezoneOffset()")
    except Exception:
        return None


def find_image_quota_marker(text):
    normalized = normalize_notice_text(text)
    for marker in IMAGE_QUOTA_MARKERS:
        normalized_marker = normalize_notice_text(marker)
        if normalized_marker in normalized:
            return marker
    for pattern in IMAGE_QUOTA_PATTERNS:
        match = pattern.search(normalized)
        if match:
            return match.group(0)
    return None


def response_signature(snapshot):
    texts = snapshot["assistant"]
    last = texts[-1] if texts else ""
    return {
        "count": len(texts), "last_len": len(last), "last_tail": last[-500:],
        "diagnostics": snapshot.get("diagnostics", {}),
        "notices": [normalize_notice_text(text) for text in snapshot.get("notices", [])],
    }


def quota_evidence(snapshot, before, assistant_changed):
    """Only new alerts and fresh assistant content can exhaust an account."""
    replies = snapshot.get("assistant", [])
    if before is not None:
        if not before or before.get("error"):
            return None
        count = before.get("count", 0)
        if not assistant_changed:
            replies = []
        elif len(replies) > count:
            replies = replies[count:]
        else:
            replies = replies[-1:]

    for index, text in enumerate(replies):
        if find_image_quota_marker(text):
            return "\n".join(replies[index:]) if before is not None else text

    # A toast or dialog can block submission before an assistant turn exists.
    previous = set(before.get("notices", [])) if before is not None else set()
    for text in snapshot.get("notices", []):
        if normalize_notice_text(text) not in previous and find_image_quota_marker(text):
            return text
    return None
