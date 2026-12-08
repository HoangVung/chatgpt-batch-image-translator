"""Synthetic DOM snapshots for offline translation and math regression tests."""
from copy import deepcopy


def sample_conversation():
    url = 'https://chatgpt.com/c/synthetic-page-114'
    prompt = 'dịch bản chép lại'
    formulas = [{'representation': 'latex_annotation', 'raw': f'x_{{{i}}}^2 + {i}'}
                for i in range(1, 67)]
    paragraphs = [f"HÌNH {i}. Tính giá trị biểu thức {f['raw']}."
                  for i, f in enumerate(formulas, 1)]
    text = '\n'.join(paragraphs)
    html = ''.join(
        f'<p>HÌNH {i}. Tính giá trị biểu thức <span class="katex"><math>'
        f'<annotation encoding="application/x-tex">{f["raw"]}</annotation>'
        '</math></span>.</p>' for i, f in enumerate(formulas, 1)
    )
    rows = [
        {'role': 'user', 'id': None, 'text': 'Chép bài tập mẫu.'},
        {'role': 'assistant', 'id': 'sample-answer-1', 'text': 'Evaluate each expression.'},
        {'role': 'user', 'id': None, 'text': prompt},
        {'role': 'assistant', 'id': 'sample-answer-2', 'text': text,
         'html': html, 'formulas': formulas},
    ]

    def snapshot(messages):
        return {'supported': False, 'conversation_url': url, 'generating': False,
                'messages': deepcopy(messages)}

    audit = {
        'version': 'capture-audit-v1', 'before': snapshot(rows[:2]),
        'after': snapshot(rows), 'stable_after': snapshot(rows),
        'expected_prompt': prompt, 'page_session_id': 'sample-session',
        'capture_token': 'sample-capture', 'attempt': 1, 'batch_id': 'sample-batch',
        'page_id': 'sample-page', 'source_path': 'sample/page.png', 'source_sha256': '0' * 64,
        'origin': 'worker_dom_capture_unattested',
        'completion_basis': 'existing_worker_wait_and_two_equal_snapshots',
    }
    observation = [{'selection_id': row['id'], 'text': row['text'],
                    'content_html': row.get('html', '')} for row in rows]
    return {'capture_audit': audit, 'corroboration': {'conversation_url': url, 'messages': observation}}
