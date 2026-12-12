import csv
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path


FAILED_STATUSES = frozenset({"fail", "failed", "manual", "error"})


def read_latest_progress(progress_file):
    """Return the last recorded row for each source file in a progress CSV."""
    latest = {}
    progress_path = Path(progress_file)

    if not progress_path.exists():
        return latest

    with progress_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            file_name = (row.get("file") or "").strip()
            if file_name:
                latest[file_name] = row

    return latest


def latest_failed_rows(progress_file):
    """Return only files whose most recent progress row is a failure."""
    return [
        row
        for row in read_latest_progress(progress_file).values()
        if (row.get("status") or "").strip().lower() in FAILED_STATUSES
    ]


def parse_source_numbers(img):
    parts = img.stem.split("_")
    def number(i):
        try:
            return int(parts[i])
        except (ValueError, IndexError):
            return 999999999
    return number(0), number(1)


def get_output_name(img):
    """
    73_129.jpg -> 00073_00129VN.png
    """
    left, right = parse_source_numbers(img)

    if left == 999999999 or right == 999999999:
        raise Exception(f"Tên file nguồn không đúng dạng số_trang_sốthứtự: {img.name}")

    return f"{left:05d}_{right:05d}VN.png"


def match_start_file(img, start_value):
    if not start_value:
        return False

    value = start_value.lower().strip()
    name = img.name.lower()
    stem = img.stem.lower()

    if value == name:
        return True

    if value == stem:
        return True

    left, right = parse_source_numbers(img)

    if left != 999999999 and value == str(left):
        return True

    if right != 999999999 and value == str(right):
        return True

    return False


def find_start_matches(images, start_value):
    value = start_value.lower().strip()
    exact = [img for img in images if value in {img.name.lower(), img.stem.lower()}]
    if exact:
        return exact
    return [img for img in images if match_start_file(img, start_value)]


class JobImages(list):
    """Selected pages retain the full source index for legacy names."""
    def __init__(self, sources, start):
        super().__init__(sources[start:])
        self.page_counts = Counter(parse_source_numbers(img)[0] for img in sources)


def reconcile(images, latest, exists, legacy):
    counts = getattr(images, "page_counts", None)
    if counts is None:
        counts = Counter(parse_source_numbers(img)[0] for img in images)
    pending, failed, done = [], [], []
    for img in images:
        status = latest.get(img.name, {}).get("status", "")
        if exists(img) or (status == "done" and legacy(img, counts)):
            done.append(img)
        elif status in FAILED_STATUSES:
            failed.append(img)
        else:
            pending.append(img)
    return {
        "total": len(images), "done": len(done), "failed": len(failed),
        "pending": len(pending), "pending_files": pending,
        "state": "complete" if len(done) == len(images) else
                 "needs_retry" if not pending else "pending",
    }


def response_marker(signature):
    """A comparable marker without retaining chat content or download links."""
    return sha256(repr(signature).encode("utf-8")).hexdigest() if signature else None


def select_sources(images, start_from, require_single_match=False):
    if not start_from:
        return images

    matches = find_start_matches(images, start_from)
    if not matches:
        raise ValueError(f"Không tìm thấy ảnh bắt đầu: {start_from}")
    if require_single_match and len(matches) != 1:
        raise ValueError(
            f"'{start_from}' khớp với {len(matches)} ảnh. "
            "Hãy nhập đầy đủ tên file để chạy lại đúng một ảnh."
        )

    first_match = matches[0]
    index = images.index(first_match)
    print(f"▶ Bắt đầu từ ảnh: {first_match.name}")
    return JobImages(images, index)


def check_previous_submit(previous, all_images, images, mode, exists):
    """Only a deliberate retry of this exact page may override a pending confirmation."""
    if not previous.is_file():
        return
    prior = json.loads(previous.read_text(encoding="utf-8-sig"))
    if prior.get("stage") not in {"send_unconfirmed", "transcription_unconfirmed"}:
        return
    name = prior.get("current_image")
    if mode == "force" and images and images[0].name == name:
        return
    if any(img.name == name and not exists(img) for img in all_images):
        raise RuntimeError(f"{name}: Chưa xác nhận đã gửi. Kiểm tra cuộc trò chuyện trước khi chạy lại một ảnh.")


class PromptSendUncertainError(RuntimeError):
    """A submit may have happened. Never schedule an automatic retry."""


def submit_once(send, page, prompt, step, baseline, **kwargs):
    try:
        return send(page, prompt, **kwargs)
    except PromptSendUncertainError as exc:
        exc.step = step
        exc.baseline = response_marker(baseline)
        raise
