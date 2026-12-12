"""Read visible assistant text and notices for both batch workers."""

from worker_control import WorkerStopRequested


def stop_on_unusual_activity(page):
    """Stop the entire batch, bypassing per-image retries and account fallback."""
    try:
        blocked = page.evaluate(r"""
            () => {
                const warning = /(?:our systems have detected unusual activity|unusual activity (?:has been )?detected|(?:đã )?phát hiện(?: thấy)? hoạt động bất thường)/i;
                // The error can be plain text outside any assistant turn or alert.
                const body = document.body;
                if (!body || !warning.test(body.innerText.replace(/\s+/g, ' '))) return false;
                const ignored = 'nav, aside, textarea, [contenteditable=true], [hidden], ' +
                    '[aria-hidden=true], .sr-only, script, style, .markdown, ' +
                    '[data-message-author-role=user], [data-turn=user], [data-markdown-text-style], ' +
                    '[data-conversation-role=user], [data-content-search-unit-key$=":user"], ' +
                    '[data-chatgpt-search-unit-key$=":user"]';
                const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
                const range = document.createRange();
                const parts = [];
                let node;
                while ((node = walker.nextNode())) {
                    const el = node.parentElement;
                    if (!node.nodeValue.trim() || el.closest(ignored)) continue;
                    if (getComputedStyle(el).visibility !== 'visible') continue;
                    range.selectNodeContents(node);
                    if (range.getClientRects().length) parts.push(node.nodeValue);
                }
                return warning.test(parts.join(' ').replace(/\s+/g, ' '));
            }
        """)
    except Exception:
        # Navigation can temporarily destroy the execution context.
        return
    if blocked is True:
        print("⚠ ChatGPT báo hoạt động bất thường (Unusual activity). Dừng cả lô, "
              "không gửi lại hoặc đổi tài khoản. Hãy thử thủ công sau.", flush=True)
        raise WorkerStopRequested("ChatGPT báo hoạt động bất thường (Unusual activity). Kiểm tra thủ công trước khi tiếp tục.")

USER_MESSAGE_SELECTOR = (
    '[data-message-author-role="user"], [data-turn="user"], '
    '[data-markdown-text-style="user-message"], [data-conversation-role="user"], '
    '[data-testid*="user" i], user-query, .user-query, .user-message, '
    '[data-chatgpt-search-unit-key$=":user"], [data-content-search-unit-key$=":user"]'
)
ASSISTANT_MESSAGE_SELECTOR = (
    '[data-message-author-role="assistant"], [data-turn="assistant"], '
    '[data-testid*="assistant" i], model-response, message-content, '
    '.message-content, .model-response-text, '
    '[data-chatgpt-search-unit-key$=":assistant"], '
    '[data-content-search-unit-key$=":assistant"], '
    '[data-markdown-text-style="assistant-message"], [data-conversation-role="assistant"]'
)


def get_assistant_response_snapshot(page):
    """Read response content, keeping controls and empty wrappers out of the count."""
    return page.evaluate(r"""
            ({userSelector, assistantSelector}) => {
                const ignoredSelector = userSelector + ', #prompt-textarea, textarea, ' +
                    '[contenteditable="true"], .input-area-container, rich-textarea, ' +
                    'button, [role="button"], [role="toolbar"], svg, script, style, ' +
                    '[hidden], [aria-hidden="true"], .sr-only, nav, aside';
                // A display:contents wrapper has no rectangle, even when its
                // headings are visible. Check rendered text, not the wrapper.
                const range = document.createRange();
                const readText = (node) => {
                    if (node.closest(ignoredSelector)) return '';
                    const parts = [];
                    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
                    let textNode;
                    while ((textNode = walker.nextNode())) {
                        const parent = textNode.parentElement;
                        if (!textNode.nodeValue.trim() || !parent || parent.closest(ignoredSelector)) continue;
                        if (getComputedStyle(parent).visibility !== 'visible') continue;
                        range.selectNodeContents(textNode);
                        const rect = range.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) parts.push(textNode.nodeValue);
                    }
                    return parts.join(' ').replace(/\s+/g, ' ').trim();
                };

                // Include markdown even when an old/empty turn already matched.
                // Assistant-named action buttons must never replace the answer.
                // The current ChatGPT browser UI uses role-specific search units.
                // Its search-turn wrapper contains BOTH user and assistant content.
                const candidateSelector = assistantSelector + ', .markdown, [data-testid^="conversation-turn-"]';
                const candidates = new Set(document.querySelectorAll(candidateSelector));
                // Some turns expose the assistant role only on a screen-reader
                // heading before the answer. Stay inside that turn and stop at
                // the next role boundary so a prompt cannot become a reply.
                for (const label of document.querySelectorAll('[data-conversation-role="assistant"].sr-only')) {
                    if (!label.closest('[data-chatgpt-search-turn-key], [data-content-search-turn-key], article')) continue;
                    for (let node = label.nextElementSibling; node; node = node.nextElementSibling) {
                        if (node.matches('[data-conversation-role], ' + userSelector)) break;
                        if (node.matches('[data-chatgpt-selection-message-id], [data-message-id]') ||
                            node.querySelector('h1, h2, h3, h4, h5, h6, [role="heading"]')) {
                            candidates.add(node);
                            break;
                        }
                    }
                }
                let entries = [...candidates]
                    .filter(node => !node.matches('[data-testid^="conversation-turn-"]') ||
                        !node.querySelector(userSelector))
                    .map((node) => ({node, text: readText(node)}))
                    .filter((entry) => entry.text.length > 0);

                // Keep the outer content-bearing response so tool cards and
                // sibling paragraphs are retained and each turn is counted once.
                entries = entries.filter((entry) => !entries.some(
                    (other) => other !== entry && other.node.contains(entry.node)
                ));
                // Fallback nodes can precede a later, explicitly marked reply.
                entries.sort((a, b) => a.node.compareDocumentPosition(b.node) &
                    Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1);
                const notices = Array.from(document.querySelectorAll(
                    '[role="alert"], [role="status"], [role="dialog"], [role="alertdialog"], ' +
                    '[aria-live], [data-testid*="toast" i], [data-testid*="status" i], ' +
                    '[data-testid*="rate-limit" i], [data-testid*="quota" i]'
                )).filter(node => !node.querySelector(userSelector) && !node.closest(assistantSelector))
                  .map(readText).filter(Boolean);

                return {
                    assistant: entries.map((entry) => entry.text),
                    notices,
                    diagnostics: {candidates: candidates.size, responses: entries.length}
                };
            }
        """, {"userSelector": USER_MESSAGE_SELECTOR, "assistantSelector": ASSISTANT_MESSAGE_SELECTOR})
