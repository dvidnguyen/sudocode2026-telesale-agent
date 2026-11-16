"""Consumer-facing synthetic uncertainty raising regressions."""
import asyncio
import json
import sys

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.c5 import C5Pipeline, CallIdentity
from core.c5.__main__ import main
from core.memory.consolidate import ConsolidateResult


class Model:
    def __init__(self, response):
        self.response = response
        self.calls = 0

    async def ainvoke(self, messages):
        self.calls += 1
        if isinstance(self.response, Exception):
            raise self.response
        return AIMessage(json.dumps(self.response, ensure_ascii=False))


@pytest.mark.parametrize('response,status', [({'uncertain_cases': []}, 'completed'), (RuntimeError('secret'), 'failed')])
async def test_observed_uncertainty_survives_empty_or_error_and_is_visible(monkeypatch, capsys, response, status):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity('cli', '', '', '', '', 'synthetic')
    (await pipeline.start(call))
    messages = [HumanMessage('Thiết bị giả lập có chế độ ban đêm không?'), AIMessage('Em chưa có thông tin về chế độ đó.')]
    model = Model(response)
    result = await pipeline.finish(call, messages, ConsolidateResult(), model=model)
    assert result['status'] == status and model.calls == 1
    candidate = (await pipeline.candidates(call))[0]
    assert candidate['question_status'] == 'unknown' and candidate['category'] is None
    assert candidate['occurrences'][0]['source_type'] == 'agent_uncertainty'
    assert candidate['occurrences'][0]['turn'] == 1
    assert 'chưa có thông tin' in candidate['occurrences'][0]['evidence']
    if status == 'completed':
        assert await pipeline.finish(call, messages, model=model) == result
        assert model.calls == 1
    await pipeline.close()
    monkeypatch.setattr(sys, 'argv', ['c5', '--synthetic-authorized', 'candidates'])
    assert await asyncio.to_thread(main) == 0
    visible = json.loads(capsys.readouterr().out)
    assert visible['call_ref'] and visible['occurrences'][0]['evidence']


async def test_resumed_answer_is_retained_and_evidenced(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity('cli', '', '', '', '', 'synthetic')
    (await pipeline.start(call))
    messages = [HumanMessage('Máy giả lập có đèn báo không?'), AIMessage('Em chưa rõ ạ.')]
    first = await pipeline.finish(call, messages, model=Model({'uncertain_cases': []}))
    assert first['status'] == 'completed'
    (await pipeline.mark_changed(call))
    messages += [HumanMessage('Em đã kiểm tra chưa?'), AIMessage('Máy có đèn báo màu xanh.')]
    model = Model({'uncertain_cases': [{'question': 'Máy giả lập có đèn báo không?', 'turn': 1, 'answered_later_turn': 2}]})
    result = await pipeline.finish(call, messages, ConsolidateResult(), model=model)
    candidates = (await pipeline.candidates(call))
    assert result['revision'] == 2 and len(candidates) == 1
    assert candidates[0]['question_status'] == 'answered'
    assert any(x['answer_turn'] == 2 for x in candidates[0]['occurrences'])
    assert any(x['source_type'] == 'agent_uncertainty' for x in candidates[0]['occurrences'])
    assert await pipeline.finish(call, messages, model=model) == result
    assert model.calls == 1
    await pipeline.close()


async def test_valid_consolidate_reuses_cases_without_extra_model(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity('cli', '', '', '', '', 'synthetic')
    (await pipeline.start(call))
    messages = [HumanMessage('Máy giả lập có đèn không?'), AIMessage('Em chưa rõ.'),
                HumanMessage('Đã kiểm tra chưa?'), AIMessage('Máy có đèn xanh.')]
    model = Model(RuntimeError('must not run'))
    consolidation = ConsolidateResult(open_questions_status='valid', open_questions=[], uncertain_cases=[
        {'question': 'Máy giả lập có đèn không?', 'turn': 1, 'answered_later_turn': 2}])
    result = await pipeline.finish(call, messages, consolidation, model=model)
    candidate = (await pipeline.candidates(call))[0]
    assert result['status'] == 'completed' and result['extraction_source'] == 'consolidate'
    assert model.calls == 0 and candidate['question_status'] == 'answered'
    assert any(o['source_type'] == 'consolidate_case' and o['answer_turn'] == 2 for o in candidate['occurrences'])
    await pipeline.close()


async def test_only_final_answer_is_scanned_and_fallback_is_raised(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity('cli', '', '', '', '', 'synthetic')
    (await pipeline.start(call))
    messages = [HumanMessage('Thiết bị giả lập có đèn không?'),
                AIMessage('Em chưa rõ, em kiểm tra nhé.', tool_calls=[{'name': 'catalog__search', 'args': {}, 'id': 'x'}]),
                ToolMessage('{"items": []}', tool_call_id='x'), AIMessage('Thiết bị không có đèn.'),
                HumanMessage('Chế độ giả lập khác thì sao?'),
                AIMessage('Xin lỗi, em chưa xử lý được.', response_metadata={'fallback': 'turn_error'})]
    result = await pipeline.finish(call, messages, model=Model({'uncertain_cases': []}))
    assert result['status'] == 'completed'
    cases = (await pipeline.candidates(call))
    assert len(cases) == 1
    assert cases[0]['occurrences'][0]['source_type'] == 'agent_fallback'
    assert cases[0]['occurrences'][0]['turn'] == 2
    await pipeline.close()


async def test_invalid_answer_turn_never_claims_answered(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity('cli', '', '', '', '', 'synthetic')
    (await pipeline.start(call))
    model = Model({'uncertain_cases': [{'question': 'Câu hỏi?', 'turn': 1, 'answered_later_turn': 9}]})
    result = await pipeline.finish(call, [HumanMessage('Câu hỏi?'), AIMessage('Em chưa rõ.')], model=model)
    assert result['status'] == 'failed'
    assert (await pipeline.candidates(call))[0]['question_status'] == 'unknown'
    await pipeline.close()


async def test_answer_turn_that_is_still_uncertain_does_not_resolve_other_question(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity('cli', '', '', '', '', 'synthetic')
    (await pipeline.start(call))
    messages = [HumanMessage('Máy giả lập có bộ hẹn giờ không?'), AIMessage('Em chưa rõ.'),
                HumanMessage('Em đã xác nhận được chưa?'), AIMessage('Em chưa có thông tin.')]
    model = Model({'uncertain_cases': [{'question': messages[0].text, 'turn': 1, 'answered_later_turn': 2}]})
    result = await pipeline.finish(call, messages, model=model)
    candidate = next(c for c in (await pipeline.candidates(call)) if c['question'] == messages[0].text)
    assert result['status'] == 'completed'
    assert candidate['question_status'] == 'unknown'
    assert all(o['answer_turn'] is None for o in candidate['occurrences'])
    await pipeline.close()


@pytest.mark.parametrize('reverse', [False, True])
async def test_later_unresolved_model_occurrence_supersedes_earlier_answer(tmp_path, reverse):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity('cli', '', '', '', '', 'synthetic')
    (await pipeline.start(call))
    question = 'Máy giả lập dùng được pin không?'
    messages = [HumanMessage(question), AIMessage('Em cần xác minh thêm.'),
                HumanMessage('Kết quả sao?'), AIMessage('Máy dùng được pin.'),
                HumanMessage(question), AIMessage('Em cần xác minh lại.')]
    cases = [{'question': question, 'turn': 1, 'answered_later_turn': 2},
             {'question': question, 'turn': 3, 'answered_later_turn': None}]
    result = await pipeline.finish(call, messages, model=Model({'uncertain_cases': cases[::-1] if reverse else cases}))
    candidate = (await pipeline.candidates(call))[0]
    assert result['status'] == 'completed' and candidate['question_status'] == 'unknown'
    assert len(candidate['occurrences']) == 2
    await pipeline.close()


async def test_consolidate_model_sees_no_pretool_draft(tmp_path):
    from core.memory.consolidate import extract

    messages = [HumanMessage('Máy giả lập có đèn không?'),
                AIMessage('Em chưa rõ, để kiểm tra.', tool_calls=[{'name': 'catalog__search', 'args': {}, 'id': 't'}]),
                ToolMessage('{\"items\": []}', tool_call_id='t'), AIMessage('Máy không có đèn.')]

    class Inspect:
        async def ainvoke(self, prompts):
            payload = json.loads(prompts[1].text)
            assert 'chưa rõ' not in payload['transcript']
            assert payload['final_replies'][0]['agent'] == 'Máy không có đèn.'
            return AIMessage('{\"open_questions\":[],\"uncertain_cases\":[],\"summary\":\"ok\"}')

    extracted = await extract(Inspect(), messages, [])
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity('cli', '', '', '', '', 'synthetic')
    (await pipeline.start(call))
    result = await pipeline.finish(call, messages, ConsolidateResult(open_questions_status=extracted.open_questions_status,
        open_questions=extracted.open_questions, uncertain_cases=extracted.uncertain_cases))
    assert result['status'] == 'completed' and (await pipeline.candidates(call)) == []
    await pipeline.close()


def test_fingerprint_survives_memory_transport():
    from langchain_core.messages import messages_from_dict, messages_to_dict
    from core.memory.consolidate import message_fingerprint

    messages = [HumanMessage('Câu giả lập?'),
                AIMessage('Đang kiểm tra.', tool_calls=[{'name': 'catalog__search', 'args': {}, 'id': 't'}]),
                ToolMessage('{"items":[]}', tool_call_id='t'),
                AIMessage('Em chưa rõ.', response_metadata={'fallback': 'turn_error'})]
    assert message_fingerprint(messages_from_dict(messages_to_dict(messages))) == message_fingerprint(messages)


async def test_fresh_resumed_consolidation_is_used_without_extra_call(tmp_path):
    from core.memory.consolidate import message_fingerprint

    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity('cli', '', '', '', '', 'synthetic')
    (await pipeline.start(call))
    messages = [HumanMessage('Máy giả lập có đèn không?'), AIMessage('Em chưa rõ.')]
    await pipeline.finish(call, messages, model=Model({'uncertain_cases': []}))
    (await pipeline.mark_changed(call))
    messages += [HumanMessage('Đã có thông tin chưa?'), AIMessage('Máy có đèn xanh.')]
    model = Model(RuntimeError('must not run'))
    fresh = ConsolidateResult(open_questions_status='valid', open_questions=[], message_fingerprint=message_fingerprint(messages),
        uncertain_cases=[{'question': messages[0].text, 'turn': 1, 'answered_later_turn': 2}])
    result = await pipeline.finish(call, messages, fresh, model=model)
    assert result['revision'] == 2 and result['extraction_source'] == 'consolidate' and model.calls == 0
    assert (await pipeline.candidates(call))[0]['question_status'] == 'answered'
    await pipeline.close()


@pytest.mark.parametrize('kind', ['orphan', 'empty', 'closing'])
async def test_missing_customer_context_is_visible_without_fabricated_question(monkeypatch, capsys, kind):
    from core.loop.prompts import CLOSING_CUE

    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity('cli', '', '', '', '', 'synthetic')
    (await pipeline.start(call))
    customer = {'orphan': [], 'empty': [HumanMessage('')], 'closing': [HumanMessage(CLOSING_CUE)]}[kind]
    result = await pipeline.finish(call, customer + [AIMessage('Em chưa rõ thông tin.')], model=Model(RuntimeError()))
    case = (await pipeline.candidates(call))[0]
    assert result['status'] == 'insufficient_data' and case['question'] is None
    assert case['question_missing_reason'] == {'orphan': 'no_customer', 'empty': 'empty_customer', 'closing': 'closing_cue'}[kind]
    assert case['occurrences'][0]['evidence'] == 'Em chưa rõ thông tin.'
    await pipeline.close()
    monkeypatch.setattr(sys, 'argv', ['c5', '--synthetic-authorized', 'candidates'])
    assert await asyncio.to_thread(main) == 0
    visible = json.loads(capsys.readouterr().out)
    assert visible['question'] is None and visible['question_missing_reason'] == case['question_missing_reason']


async def test_missing_question_evidence_survives_resume_without_duplicate(tmp_path):
    from core.loop.prompts import CLOSING_CUE

    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity('cli', '', '', '', '', 'synthetic')
    (await pipeline.start(call))
    messages = [HumanMessage(CLOSING_CUE), AIMessage('Em chưa rõ thông tin.')]
    await pipeline.finish(call, messages)
    (await pipeline.mark_changed(call))
    messages += [HumanMessage('Chào em.'), AIMessage('Chào bạn.')]
    await pipeline.finish(call, messages, model=Model({'uncertain_cases': []}))
    missing = [c for c in (await pipeline.candidates(call)) if c['question'] is None]
    assert len(missing) == 1 and missing[0]['occurrences'][0]['evidence'] == 'Em chưa rõ thông tin.'
    await pipeline.close()
