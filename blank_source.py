"""Prompt 1 and conservative local bypass for blank input pages."""
import os
import tempfile
from pathlib import Path

from PIL import Image

LEGACY_TRANSCRIPTION_PROMPT = "chép lại nguyên văn"
TRANSCRIPTION_PROMPT = (
    LEGACY_TRANSCRIPTION_PROMPT + ". Nếu ảnh gốc trắng thì lưu luôn ảnh trắng, không chép, không dịch và không tạo lại ảnh."
)

BLANK_SOURCE_SAVED = "blank_source_saved_locally"


def save_blank_source_as_png(source, destination):
    """Only accept near-white sources, allowing isolated scan specks at the outer edge."""
    try:
        with Image.open(source) as original:
            if min(original.size) < 80 or getattr(original, "n_frames", 1) != 1:
                return False
            original.load()
            rgb = original.convert("RGB")
            if "A" in original.getbands() or "transparency" in original.info:
                rgb = Image.new("RGB", original.size, "white")
                rgba = original.convert("RGBA")
                rgb.paste(rgba, mask=rgba.getchannel("A"))
            def nearly_white(image):
                return all(lo >= 245 and hi - lo <= 8 for lo, hi in image.getextrema())

            if not nearly_white(rgb):
                # Scanned blanks can contain a few JPEG specks right on the edge.
                w, h = rgb.size
                margin = min(8, max(1, min(w, h) // 100))
                if not nearly_white(rgb.crop((margin, margin, w - margin, h - margin))):
                    return False
                histogram = rgb.histogram()
                if any(sum(histogram[start : start + 247]) > 16 for start in (0, 256, 512)):
                    return False
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        # A broken/unreadable input is not evidence of a blank page.
        return False

    destination = Path(destination)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent, prefix=destination.name + ".", suffix=".part", delete=False
        ) as output:
            temp_path = Path(output.name)
            rgb.save(output, format="PNG")
        with Image.open(temp_path) as image:
            if image.format != "PNG" or image.size != rgb.size:
                raise OSError("Invalid local blank-page PNG")
            image.verify()
        os.replace(temp_path, destination)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return True
