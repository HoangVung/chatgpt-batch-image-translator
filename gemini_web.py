"""Gemini Web operations for the shared batch worker."""
import os
import re
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Error, TimeoutError
from worker_control import check_stop_requested, cooperative_sleep as sleep

URL = "https://gemini.google.com/app"
DEFAULT_MODEL = "Neon"
CONFIRM_SECONDS = 45
MODEL_MENU = 'button[data-test-id="bard-mode-menu-button"]:visible'
IMAGE_PROMPT = ("Hãy tạo một hình ảnh mới từ ảnh gốc đã tải lên. Thay chữ trong ảnh bằng bản dịch "
                "tiếng Việt ở trên, giữ nguyên bố cục, màu sắc và hình minh họa. Trả về hình ảnh.")
EDITOR = 'rich-textarea [contenteditable=true]:visible, .ql-editor[contenteditable=true]:visible'
TURN = 'model-response:visible'
QUERY = 'user-query:visible'
BUSY = ('button[aria-label*="Stop response" i]:visible, button[aria-label*="Stop generating" i]:visible, '
        'button[aria-label*="Dừng" i]:visible, button.stop:visible, model-response [aria-busy=true]:visible')
DOWNLOAD = re.compile(r'download full[- ]size(?: image)?|tải (?:hình )?ảnh (?:có )?kích thước đầy đủ|tải xuống ở kích thước đầy đủ|tải ảnh gốc', re.I)
LIMIT = re.compile(r"(?:reached|hit|exceeded|run out of).{0,65}(?:limit|quota|generations)|"
                   r"(?:đạt|vượt|hết).{0,50}(?:giới hạn|hạn mức|lượt)|try again (?:tomorrow|after|in \d)|"
                   r"thử lại (?:vào|sau \d)|too many requests", re.I)
REFUSAL = re.compile(r"^(?:I (?:can't|cannot|can’t|am unable to)|I'm unable to|Tôi không thể|Mình không thể|"
                     r"Yêu cầu của bạn nằm ngoài khả năng|Sorry, I can|Rất tiếc, (?:tôi|mình) không thể)", re.I)


class Paused(RuntimeError):
    """Keep the image pending and prevent automatic resubmission."""


def guard(page, stage, *, allow_usage=False):
    check_stop_requested()
    url = urlparse(page.url)
    if url.hostname != "gemini.google.com" or page.get_by_role(
            "link", name=re.compile(r"^(sign in|đăng nhập)$", re.I)).or_(
            page.get_by_role("button", name=re.compile(r"^(sign in|đăng nhập)$", re.I))).count():
        raise Paused(f"{stage} • cần đăng nhập lại Google")
    alerts = " ".join(page.locator('[role=alert]:visible, [role=status]:visible, '
                                   'mat-snack-bar-container:visible, [role=dialog]:visible').all_inner_texts())
    if LIMIT.search(alerts):
        raise Paused(f"{stage} • Gemini đã hết lượt")
    if re.search(r"unusual (?:traffic|activity)|lưu lượng truy cập bất thường|verify you are human|xác minh bạn là người", alerts, re.I):
        raise Paused(f"{stage} • Google yêu cầu xác minh")
    # Playwright may deliver a navigation event during any of the checks above.
    url = urlparse(page.url)
    if url.scheme != "https" or url.netloc != "gemini.google.com":
        raise Paused(f"{stage} • cần đăng nhập lại Google")
    if allow_usage and re.fullmatch(r"/(?:u/\d+/)?usage/?", url.path):
        return url
    if not re.match(r"^/(?:u/\d+/)?app(?:/|$)", url.path):
        raise Paused(f"{stage} • trang hiện tại không còn là cuộc trò chuyện Gemini")
    return url


def select_model(page):
    menu = page.locator(MODEL_MENU)
    try:
        menu.wait_for(state="visible", timeout=10000)
    except TimeoutError as exc:
        guard(page, "Chọn mô hình Neon")
        raise Error("không thấy nút chọn mô hình trong chat trống sau 10 giây") from exc
    pattern = re.compile(r"\b" + re.escape(DEFAULT_MODEL) + r"\b", re.I)
    def selected():
        return pattern.search((menu.get_attribute("aria-label") or "") + " " + menu.inner_text())
    # Gemini may show a non-modal onboarding hint above the composer.
    if page.locator(".cdk-overlay-pane:visible").filter(has_text=re.compile(
            "Các Gem hiện ở|Gems are now|Gems have moved", re.I)).count():
        page.keyboard.press("Escape")
    if not selected():
        menu.press("Enter", timeout=5000)
        option = page.get_by_text(pattern).filter(visible=True)
        try:
            option.first.wait_for(state="visible", timeout=5000)
            option.click(timeout=4000)
        except Error as exc:
            raise Paused("Chọn mô hình • không chọn được Neon") from exc
        for _ in range(20):
            if selected():
                break
            sleep(.25)
        else:
            raise Paused("Chọn mô hình • chưa xác nhận được Neon")
    print("Gemini • mô hình Neon")


def browser_error(exc):
    detail = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
    return detail[:240]


def empty_chat(page):
    url = urlparse(page.url)
    if url.hostname != "gemini.google.com" or not re.fullmatch(r"/(?:u/\d+/)?app/?", url.path):
        return False
    editor = page.locator(EDITOR)
    return (editor.count() == 1 and not page.locator(f"{TURN}, {QUERY}, {BUSY}").count()
            and not editor.inner_text(timeout=3000).strip() and not attachment_count(page))


def new_chat_control(page):
    name = re.compile(r"new chat|trò chuyện mới", re.I)
    return page.get_by_role("link", name=name).or_(page.get_by_role("button", name=name)).filter(visible=True)


def new_chat(page, timeout=60):
    account = re.match(r"^/u/\d+/", urlparse(page.url).path)
    target = f"https://gemini.google.com{account.group()}app" if account else URL
    # Retry only before attaching a file or submitting any prompt.
    for attempt in range(2):
        check_stop_requested()
        stage = "Mở chat"
        try:
            use_control = False
            if attempt or not empty_chat(page):
                if not attempt and urlparse(page.url).hostname == "gemini.google.com":
                    control = new_chat_control(page)
                    if control.count():
                        guard(page, stage)
                        control.first.click(timeout=3000)
                        use_control = True
                if not use_control:
                    page.goto(target, wait_until="domcontentloaded", timeout=timeout * 1000)
            wait_empty_chat(page, min(timeout, 10) if use_control else timeout, clicked=use_control)
            stage = "Chọn mô hình Neon"
            select_model(page)
            guard(page, stage)
            if not empty_chat(page):
                raise Paused("Mở chat • cuộc trò chuyện đã thay đổi khi chọn Neon")
            return
        except Error as exc:
            reason = f"{stage} • {browser_error(exc)}"
            if attempt or page.is_closed():
                raise Paused(reason) from exc
            print(f"Gemini • {reason} • thử mở lại chat một lần")


def wait_empty_chat(page, timeout, *, clicked=False):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        guard(page, "Mở chat")
        if empty_chat(page):
            return
        if not clicked and page.locator(EDITOR).count() == 1:
            control = new_chat_control(page)
            if control.count():
                control.first.click(timeout=3000)
                clicked = True
        sleep(.5)
    raise Error("chưa xác nhận được cuộc trò chuyện trống")


def prepare_image(page, source):
    """Recover a Usage redirect only before the first prompt is sent."""
    initial = urlparse(page.url)
    account = re.match(r"^/u/\d+/", initial.path)
    target = f"https://gemini.google.com{account.group()}app" if account else URL
    for attempt in range(2):
        try:
            new_chat(page)
            upload(page, source)
            wait_attached(page)
            guard(page, "Tải lên")
            return
        except (Paused, Error) as exc:
            current = urlparse(page.url)
            if (current.scheme != "https" or current.netloc != "gemini.google.com"
                    or not re.fullmatch(r"/(?:u/\d+/)?usage/?", current.path)):
                raise
            check_stop_requested()
            if attempt:
                raise Paused("Tải lên • Gemini tiếp tục chuyển sang trang hạn mức") from exc
            print("Gemini • chuyển sang trang hạn mức trước khi gửi • mở lại chat và tải lại ảnh một lần")
            page.goto(target, wait_until="domcontentloaded", timeout=60000)
            wait_empty_chat(page, 30, clicked=True)


def upload(page, source):
    guard(page, "Tải lên")
    picker = page.locator('input[type=file][accept*="image" i], input[type=file]:not([accept])')
    if picker.count() == 1:
        picker.set_input_files(str(source), timeout=5000)
        return
    page.get_by_role("button", name=re.compile(
        r"uploads|add files|upload files|nội dung tải lên|thêm tệp|thêm tệp và công cụ", re.I
    )).first.click(timeout=5000)
    more = page.get_by_role("button", name=re.compile("other upload options|lựa chọn tải lên khác", re.I))
    if more.count():
        more.first.click(timeout=3000)
    item = page.get_by_text(re.compile(r"^(upload files?|tải tệp lên|tải tệp từ máy tính)$", re.I))
    with page.expect_file_chooser(timeout=8000) as chooser:
        item.first.click(timeout=5000)
    chooser.value.set_files(str(source))


def attachments(page):
    return page.locator('input-area-v2 img:visible, .input-area-container img:visible, '
                        'file-preview img:visible, .attachment-container img:visible, '
                        'uploader-file-preview img:visible').filter(visible=True)


def attachment_count(page):
    return attachments(page).evaluate_all("""imgs => imgs.filter(i =>
        !i.closest('user-query,model-response,aside,nav,button') &&
        i.complete && i.naturalWidth && i.width >= 40 && i.height >= 40 &&
        !/avatar|emoji|data:image\\/svg/i.test(i.src.slice(0,100))).length""")


def wait_attached(page, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        guard(page, "Tải lên")
        count = attachment_count(page)
        if count > 1:
            raise Paused("Tải lên • phát hiện nhiều ảnh đính kèm")
        if count == 1 and not page.locator('input-area-v2 [role=progressbar]:visible, '
                                           '.input-area-container [role=progressbar]:visible').count():
            return True
        sleep(.5)
    raise Paused("Tải lên • chưa xác nhận được ảnh đính kèm")


def candidates(turn):
    return turn.locator("img:visible").evaluate_all("""imgs => imgs.filter(i =>
        !i.closest('user-query,aside,nav,.preview-image-button') && i.complete &&
        i.naturalWidth >= 80 && i.naturalHeight >= 80 && i.width >= 80 && i.height >= 80 &&
        !/avatar|emoji|data:image\\/svg/i.test(i.src.slice(0,100))
    ).map(i => i.currentSrc || i.src)""")


def submit(page, prompt, stage, *, image=False, attached=False, timeout=900, stable=4):
    """Submit once. Only a new user turn followed by its model turn can complete it."""
    guard(page, stage)
    users, turns = page.locator(QUERY), page.locator(TURN)
    u, n = users.count(), turns.count()
    if u != n or page.locator(BUSY).count():
        raise Paused(f"{stage} • lượt trước chưa kết thúc")
    old = set(page.locator('img').evaluate_all('imgs => imgs.map(i => i.currentSrc || i.src)')) if image else set()
    editor = page.locator(EDITOR)
    editor.fill(prompt, timeout=8000)
    if editor.inner_text().strip() != prompt or (attached and attachment_count(page) != 1):
        raise Paused(f"{stage} • chưa xác nhận được nội dung gửi")
    send = page.locator('button.send-button:visible, button[aria-label="Send message" i]:visible, '
                        'button[aria-label="Gửi tin nhắn" i]:visible, button[aria-label="Gửi" i]:visible, '
                        'button[aria-label="Send" i]:visible, button[aria-label="Gửi câu lệnh" i]:visible')
    ready = time.monotonic() + 15
    while time.monotonic() < ready:
        guard(page, stage)
        if send.count() == 1 and send.is_enabled() and send.get_attribute("aria-disabled") != "true":
            break
        sleep(.25)
    else:
        raise Paused(f"{stage} • nút gửi chưa sẵn sàng")
    chat = urlparse(page.url)
    can_restore = re.fullmatch(r"/(?:u/\d+/)?app/[\w-]+/?", chat.path)
    try:
        send.click(timeout=5000)
    except Error as exc:
        print(f"Gemini • chưa xác nhận được nút gửi ({type(exc).__name__})")
        # A timeout may happen after dispatch. Observe, never submit twice.
    start = time.monotonic()
    confirm_since = start
    restored = False
    last, since = None, start
    while time.monotonic() - start < timeout:
        current = guard(page, stage, allow_usage=bool(can_restore))
        if can_restore and re.fullmatch(r"/(?:u/\d+/)?usage/?", current.path):
            check_stop_requested()
            if restored:
                raise Paused(f"{stage} • Gemini tiếp tục chuyển sang trang hạn mức")
            print("Gemini • quay lại chat từ trang hạn mức để kiểm tra lệnh đã gửi")
            page.goto(chat.geturl(), wait_until="domcontentloaded", timeout=30000)
            restored = True
            confirm_since = time.monotonic()
            last = None
            continue
        if can_restore and current.path != chat.path:
            raise Paused(f"{stage} • không khôi phục được đúng cuộc trò chuyện")
        now = time.monotonic()
        user_count = users.count()
        if user_count > u + 1 or turns.count() > n + 1:
            raise Paused(f"{stage} • có lượt ngoài dự kiến")
        queries = users.all_inner_texts()
        if can_restore and urlparse(page.url).path != current.path:
            continue
        if user_count != u + 1 or len(queries) != u + 1 or prompt not in queries[-1]:
            last = None
            if now - confirm_since > CONFIRM_SECONDS:
                if (can_restore and not restored and user_count == u and turns.count() == n
                        and not page.locator(BUSY).count()):
                    print(f"Gemini • {stage} • mở lại đúng chat để kiểm tra lệnh đã gửi")
                    page.goto(chat.geturl(), wait_until="domcontentloaded", timeout=30000)
                    restored = True
                    confirm_since = time.monotonic()
                    continue
                raise Paused(f"{stage} • chưa xác nhận được lệnh mới ({user_count}/{u + 1} lệnh, "
                             f"{turns.count()} phản hồi), đã dừng để tránh gửi trùng")
        elif turns.count() == n + 1:
            turn = turns.last
            # Thinking summaries can precede an empty answer for several seconds.
            text = re.split(r"(?im)^\s*(?:Gemini đã nói|Gemini said)\s*$",
                            turn.inner_text(), maxsplit=1)[-1].strip()
            if LIMIT.search(text[:350]):
                raise Paused(f"{stage} • Gemini đã hết lượt")
            busy = bool(page.locator(BUSY).count())
            urls = list(dict.fromkeys(src for src in candidates(turn) if src not in old)) if image else []
            state = (text, urls)
            if busy or state != last:
                last, since = state, now
            elif now - since >= stable:
                if can_restore and urlparse(page.url).path != current.path:
                    continue
                if len(urls) > 1:
                    raise Paused(f"{stage} • có nhiều ảnh kết quả")
                if urls:
                    return urls[0]
                if image and re.search(
                        r"(?:tôi|mình) chỉ có thể tạo (?:ra )?văn bản|I can only (?:generate|produce) text", text, re.I):
                    raise Paused(f"{stage} • Gemini chỉ trả văn bản")
                if REFUSAL.search(text):
                    raise Paused(f"{stage} • Gemini từ chối yêu cầu")
                if text and not image:
                    return text
        sleep(.5)
    raise Paused(f"{stage} • chưa xác nhận được kết quả, đã dừng để tránh gửi trùng")


def download(page, destination, src, normalize, validate):
    """Prefer the full-size action on the exact result, then its own viewer."""
    path = Path(destination)
    for attempt in range(3):
        guard(page, "Tải ảnh")
        turn = page.locator(TURN).last
        if candidates(turn) != [src]:
            raise Paused("Tải ảnh • không còn xác định được đúng ảnh")
        imgs = turn.locator("img:visible")
        index = imgs.evaluate_all("(imgs, src) => imgs.findIndex(i => (i.currentSrc || i.src) === src)", src)
        if index < 0:
            raise Paused("Tải ảnh • ảnh đã thay đổi")
        target = imgs.nth(index)
        viewer = False
        try:
            target.hover(timeout=4000)
            button = turn.get_by_role("button", name=DOWNLOAD)
            if not button.count() or attempt == 1:
                target.click(timeout=4000)
                viewer = True
                button = page.locator('[role=dialog]:visible, .cdk-overlay-pane:visible, '
                                      'image-viewer:visible').get_by_role("button", name=DOWNLOAD)
            with tempfile.TemporaryDirectory(dir=path.parent) as folder:
                raw, png = Path(folder) / "raw", Path(folder) / "verified.png"
                with page.expect_download(timeout=30000) as event:
                    button.click(timeout=5000)
                event.value.save_as(str(raw))
                png.write_bytes(normalize(raw.read_bytes()))
                if not validate(png):
                    raise ValueError("PNG không hợp lệ")
                check_stop_requested()
                os.replace(png, path)
                return True
        except (Error, OSError, ValueError) as exc:
            print(f"Gemini • tải bản đầy đủ lần {attempt + 1} thất bại ({type(exc).__name__})")
        finally:
            if viewer and not page.is_closed():
                try:
                    page.keyboard.press("Escape")
                except Error:
                    pass
    raise Paused("Tải ảnh • chưa tải được bản đầy đủ, giữ nguyên tệp cũ")
