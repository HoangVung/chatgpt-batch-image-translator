"""ChatGPT may return a downloadable PNG instead of an image-generation card."""

from playwright.sync_api import Error as PlaywrightError

from response_reader import ASSISTANT_MESSAGE_SELECTOR, USER_MESSAGE_SELECTOR


PREFIX = "chatgpt-png:"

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


def download(page, key):
    handle = page.evaluate_handle(_FIND, _args(key))
    try:
        control = handle.as_element()
        if control is None:
            raise ValueError("Không còn tìm thấy tệp PNG đã chọn")
        with page.expect_download(timeout=30000) as event:
            control.click(timeout=5000)
        item = event.value
        try:
            return item.path().read_bytes()
        finally:
            item.delete()
    finally:
        handle.dispose()
