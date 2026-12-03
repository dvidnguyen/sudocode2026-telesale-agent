"""Select a recorded customer turn without substituting the extracted C.5 summary."""
from __future__ import annotations

import hashlib
import json


def replay_context(context: dict, question: str, requested_turn: int | None = None) -> dict:
    if not context.get('available') or context.get('source_kind') == 'restricted':
        return {'replay': None, 'options': [], 'reason': context.get('reason') or 'not_found'}
    turns = [{'turn': t['turn'], 'question': t['customer_text'], 'answer': t.get('agent_text') or ''}
             for t in context.get('turns', []) if t.get('customer_text', '').strip()]
    options = [{'turn': t['turn'], 'question': t['question']} for t in turns]
    marked = [t for t in turns if t['turn'] in context.get('highlight_turns', [])]
    exact = [t for t in (marked or turns) if t['question'].strip() == question.strip()]
    if requested_turn is not None:
        selected = next((t for t in turns if t['turn'] == requested_turn), None)
        if selected is None:
            raise ValueError('Không tìm thấy lượt đã chọn trong cuộc gọi gốc.')
    elif len(exact) == 1:
        selected = exact[0]
    elif len(marked) == 1:
        selected = marked[0]
    elif len(turns) == 1:
        selected = turns[0]
    else:
        return {'replay': None, 'options': options, 'reason': 'select_turn'}
    # Never include the target's old answer or any later turn in the replay input.
    history = [t for t in turns if t['turn'] < selected['turn']]
    replay = {'before': selected, 'history': history, 'session_id': context.get('session_id'),
              'source_kind': context.get('source_kind')}
    replay['fingerprint'] = hashlib.sha256(json.dumps(replay, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return {'replay': replay, 'options': options, 'reason': None}
