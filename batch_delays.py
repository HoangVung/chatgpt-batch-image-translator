"""Local pacing settings shared by both desktop shells and workers."""

DELAY_DEFAULTS = {
    "after_transcription_seconds": "15",
    "after_translation_seconds": "30",
    "between_images_seconds": "60",
}
DELAY_PREFIX = "__BATCH_DELAY__="


def read_delays(settings):
    delays = {}
    for key, default in DELAY_DEFAULTS.items():
        value = str(settings.get(key, default)).strip()
        if not value.isascii() or not value.isdigit() or len(value) > 5 or int(value) > 86400:
            raise ValueError("Thời gian nghỉ phải là số nguyên từ 0 đến 86400 giây."
                             if settings.get("language") != "en" else
                             "Delays must be whole numbers from 0 to 86400 seconds.")
        delays[key] = int(value)
    return delays


def pause_between_steps(settings, key, sleep):
    seconds = read_delays(settings)[key]
    if not seconds:
        return
    label = {
        "after_transcription_seconds": "trước khi dịch",
        "after_translation_seconds": "trước khi tạo ảnh",
        "between_images_seconds": "trước ảnh tiếp theo",
    }[key]
    print(f"⏸ Nghỉ {seconds} giây {label}", flush=True)
    for remaining in range(seconds, 0, -1):
        print(f"{DELAY_PREFIX}{remaining}", flush=True)
        sleep(1)
    print(f"{DELAY_PREFIX}0", flush=True)
