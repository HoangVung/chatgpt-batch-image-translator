"""ChatGPT may return a downloadable PNG instead of an image-generation card."""

import re

from playwright.sync_api import Error as PlaywrightError

from response_reader import ASSISTANT_MESSAGE_SELECTOR, USER_MESSAGE_SELECTOR


PREFIX = "chatgpt-png:"
DOWNLOAD_TIMEOUT_MS = 30000

# Re-resolve the same control after the stability wait. Never treat an upload,
# a filename in prose or an external Markdown link as a download button.
_FIND = r"""
({user, assistant, target, prefix}) => {
    const users = document.querySelectorAll(user);
    const lastUser = users[users.length - 1];
    const results = [];
    for (const el of document.querySelectorAll('a, button, [role="link"], [role="button"]')) {
        if (el.closest(user + ', aside, nav, form, [contenteditable=true], [aria-hidden=true], [hidden]') ||
            !el.getClientRects().length || getComputedStyle(el).visibility === 'hidden' ||
            el.matches(':disabled, [aria-disabled=true]')) continue;
        if (lastUser && !(lastUser.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)) continue;
        const turn = el.closest('[data-content-search-turn-key], [data-chatgpt-search-turn-key], [data-testid^="conversation-turn-"]');
        const owner = el.closest(assistant) || (turn?.querySelector(assistant) && turn);
        if (!owner) continue;
        const href = el.getAttribute('href') || '';
        let label = [el.innerText, el.getAttribute('aria-label'), el.title,
                     el.getAttribute('download')].filter(Boolean).join(' ').trim();
        const file = /\.png(?:$|[?#\s])/i;
        if (/^(download( file)?|tải (xuống|tệp))$/i.test(label)) {
            const card = el.closest('[data-testid*="file" i], [data-testid*="attachment" i]');
            if (card && file.test(card.innerText)) label += ' ' + card.innerText;
        }
        const download = /(?:tải|download)[\s\S]*\bpng\b/i.test(label);
        if (!(file.test(label) || file.test(href) || download)) continue;
        if (href && href !== '#' && !/^(sandbox:\/mnt\/data\/|blob:|data:image\/png[;,])/i.test(href)) {
            if (!URL.canParse(href, location.href)) continue;
            const url = new URL(href, location.href);
            if (url.origin !== location.origin || !/^https?:$/.test(url.protocol) ||
                !(/^\/backend-api\/(?:files|estuary)\//.test(url.pathname) || el.hasAttribute('download'))) continue;
        }
        const message = owner.closest('[data-message-id]')?.dataset.messageId || users.length;
        const key = prefix + JSON.stringify([message, label, href.split('?')[0].slice(0, 200)]);
        if (target === key) return el;
        // Prefer the explicit download link to a file card that opens a preview.
        results.push({key, priority: download || el.hasAttribute('download') ? 1 : 0});
    }
    return target ? null : results.sort((a,b) => a.priority - b.priority).map(x => x.key);
}
"""


def _args(target=None):
    return dict(user=USER_MESSAGE_SELECTOR, assistant=ASSISTANT_MESSAGE_SELECTOR,
                prefix=PREFIX, target=target)


def sources(page):
    try:
        return page.evaluate(_FIND, _args())
    except PlaywrightError:
        return []  # Navigation during polling.


def _click_download(page, control):
    with page.expect_download(timeout=DOWNLOAD_TIMEOUT_MS) as event:
        control.click(timeout=5000)
    item = event.value
    try:
        return item.path().read_bytes()
    finally:
        item.delete()


def download(page, key):
    handle = page.evaluate_handle(_FIND, _args(key))
    try:
        control = handle.as_element()
        if control is None:
            raise ValueError("Không còn tìm thấy tệp PNG đã chọn")
        return _click_download(page, control)
    finally:
        handle.dispose()


# Capture the original response before clicking. The file card may be replaced
# by a viewer without ever firing Playwright's download event.
_ASSETS = r"""
(el, {user, assistant}) => {
    if (!el) return {};
    const owner = el.closest(assistant) || el.closest(
        '[data-content-search-turn-key], [data-chatgpt-search-turn-key], [data-testid^="conversation-turn-"]');
    if (!owner) return {};
    const href = el.getAttribute('href') || '';
    let direct = null;
    if (/^(blob:|data:image\/png[;,])/i.test(href)) direct = href;
    else if (href && href !== '#' && URL.canParse(href, location.href)) {
        const url = new URL(href, location.href);
        if (url.origin === location.origin && /^https?:$/.test(url.protocol) &&
            /^\/backend-api\/(files|estuary)\//.test(url.pathname)) direct = url.href;
    }
    const images = new Set();
    for (const img of owner.querySelectorAll('img')) {
        if (img.closest(user + ', form, aside, nav, [hidden], [aria-hidden=true]') ||
            !img.closest(assistant) || !img.complete || !img.getClientRects().length ||
            Math.min(img.naturalWidth, img.naturalHeight) < 80 ||
            getComputedStyle(img).visibility === 'hidden' || /avatar|emoji/i.test(img.alt)) continue;
        const src = img.currentSrc || img.src;
        if (/^(blob:|data:image\/|https?:)/i.test(src)) images.add(src);
    }
    return {direct, preview: images.size === 1 ? [...images][0] : null};
}
"""


def download_methods(page, key, fetch_browser, fetch_session, read_loaded):
    """Yield fallbacks lazily so a successful download never triggers another click."""
    assets = {}
    try:
        handle = page.evaluate_handle(_FIND, _args(key))
        try:
            assets = handle.evaluate(_ASSETS, _args())
        finally:
            handle.dispose()
    except PlaywrightError:
        pass
    dialogs = page.locator('dialog:visible, [role="dialog"]:visible')
    had_dialog = dialogs.count() > 0
    yield "tệp PNG đính kèm", lambda: download(page, key)

    direct = assets.get("direct")
    if direct:
        yield "liên kết PNG trực tiếp", lambda: fetch_browser(page, direct)
        if direct.startswith(("https://", "http://")):
            yield "phiên đăng nhập PNG", lambda: fetch_session(page, direct)

    if not had_dialog and dialogs.count() == 1 and dialogs.locator("img:visible").count() == 1:
        viewer = dialogs.locator("img:visible").evaluate("""img => {
            if (!img.complete || Math.min(img.naturalWidth, img.naturalHeight) < 80) return null;
            return img.currentSrc || img.src;
        }""")
        button = dialogs.get_by_role(
            "button", name=re.compile(r"^(download( image| file)?|tải( ảnh| tệp)? xuống|tải ảnh)$", re.I)
        )
        if viewer and button.count() == 1 and button.is_visible() and button.is_enabled():
            yield "nút tải trong cửa sổ xem PNG", lambda: _click_download(page, button)
        if viewer:
            yield "ảnh trong cửa sổ xem PNG", lambda: read_loaded(page, viewer)

    preview = assets.get("preview")
    if preview:
        yield "ảnh xem trước trong phản hồi", lambda: read_loaded(page, preview)
