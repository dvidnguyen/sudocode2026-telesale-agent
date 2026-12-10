import pytest

from gateway.knowledge_replay import replay_context


def original():
    return {'available': True, 'source_kind': 'ui', 'session_id': 'source', 'highlight_turns': [2], 'turns': [
        {'turn': 1, 'customer_text': 'Máy Fatz công suất bao nhiêu?', 'agent_text': '80 W.'},
        {'turn': 2, 'customer_text': 'Dải giữ ấm bao nhiêu? Không đoán nhé.', 'agent_text': 'Chưa có tài liệu.'},
        {'turn': 3, 'customer_text': 'Chào em.', 'agent_text': 'Chào chị.'},
    ]}


def test_exact_turn_reuses_prefix_and_excludes_target_answer_and_future():
    got = replay_context(original(), 'Dải nhiệt máy Fatz')['replay']
    assert got['before']['question'] == 'Dải giữ ấm bao nhiêu? Không đoán nhé.'
    assert got['before']['answer'] == 'Chưa có tài liệu.'
    assert got['history'] == [{'turn': 1, 'question': 'Máy Fatz công suất bao nhiêu?', 'answer': '80 W.'}]
    edited = original()
    edited['turns'][0]['agent_text'] = '90 W.'
    assert replay_context(edited, 'Dải nhiệt máy Fatz')['replay']['fingerprint'] != got['fingerprint']


def test_ambiguous_original_requires_selection_instead_of_last_turn_guess():
    ctx = original()
    ctx['highlight_turns'] = [1, 2]
    assert replay_context(ctx, 'Câu tổng hợp')['reason'] == 'select_turn'
    assert replay_context(ctx, 'Câu tổng hợp', 2)['replay']['before']['turn'] == 2
    with pytest.raises(ValueError):
        replay_context(ctx, 'Câu tổng hợp', 99)


def test_missing_and_restricted_contexts_never_supply_a_fabricated_baseline():
    assert replay_context({'available': False}, 'Câu hỏi')['replay'] is None
    ctx = {**original(), 'source_kind': 'restricted', 'reason': 'restricted'}
    got = replay_context(ctx, 'Câu hỏi')
    assert got == {'replay': None, 'options': [], 'reason': 'restricted'}
