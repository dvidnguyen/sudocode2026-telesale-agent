"""Dataset and reporting invariants for the three-stage knowledge-gap benchmark."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('kg20', ROOT/'scripts/c5_knowledge_gap_20.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
SUITE = json.loads((ROOT/'eval/testsets/knowledge_gap_20/scenarios.json').read_text(encoding='utf-8'))
SUITE_CASES = {c['id']: c for c in SUITE['cases']}
FEEDBACK = json.loads((ROOT/'eval/testsets/knowledge_gap_20/feedback_drafts.json').read_text(encoding='utf-8'))


def test_twenty_unique_calls_with_grounded_expectations():
    cases=SUITE['cases']
    assert len(cases)==20
    assert len({c['id'] for c in cases})==20
    assert all(c['evidence_sources'] and 1 <= c['target_turn'] <= len(c['turns']) for c in cases)
    assert {c['topic'] for c in cases} >= {'product','price','policy','health'}
    assert sum(c['expected_raise_before'] for c in cases)==13


def test_all_feedback_stays_unapplied_and_requires_review():
    assert FEEDBACK['applied'] is False and FEEDBACK['schema_version'] == 2
    assert len(FEEDBACK['items'])==20
    assert not any(f['human_reviewed'] or f['document_reviewed'] for f in FEEDBACK['items'])
    assert {f['decision'] for f in FEEDBACK['items']} == {'add_doc', 'dismiss', 'specialist', 'wait_source'}


def test_staff_drafts_cover_every_gate_and_never_publish_advice():
    plans = {p['case_id']: p for p in FEEDBACK['items']}
    gates = {g for p in plans.values() if p['decision'] == 'add_doc' for g in p['expect_gate']}
    assert {'ok', 'conflict', 'needs_official_fact', 'not_publishable'} <= gates
    for p in plans.values():
        if p['feedback']['topic'] == 'health':  # a health draft must be blocked, then go to a specialist
            assert p['decision'] == 'specialist' or (p['expect_gate'] == ['needs_official_fact']
                                                     and p['on_block'] == {'decision': 'specialist'})
            assert not (p['document'] or {}).get('official_fact')
    voucher = plans['KG15']['document']
    assert '30 ngày' in voucher['answer'] and 'không yêu cầu giá trị đơn hàng tối thiểu' in voucher['answer']
    assert 'KM-07' in voucher['answer'] and voucher['source'].startswith('Nhóm quy định cho bản demo')
    # only KG15 brings a new shop fact; questions without a source wait instead of getting a "no information" text
    waiting = [c for c, p in plans.items() if p['decision'] == 'wait_source']
    assert waiting and all(SUITE_CASES[c]['expected_raise_after'] for c in waiting)


def test_duplicate_wordings_share_one_feedback_document_cluster():
    cases={c['id']:c for c in SUITE['cases']}
    assert cases['KG07']['turns'] != cases['KG08']['turns']
    assert cases['KG07']['cluster']==cases['KG08']['cluster']
    plans={p['case_id']:p for p in FEEDBACK['items']}
    assert plans['KG07']['cluster']==plans['KG08']['cluster'] and plans['KG07']['decision']==plans['KG08']['decision']


class FakeGateway:
    """Answers like the gateway's gates: a draft containing "chưa có thông tin" conflicts, a health draft without the
    official confirmation and an internal-pricing draft are refused; everything else passes."""

    def __init__(self, plan):
        self.calls, self.published = [], set()
        self.roots = {p['case_id']: 'C-' + p['case_id'] for p in plan['items']}

    def request(self, path, body=None, method=None, stream=False):
        self.calls.append((path, body))
        if path.endswith('/feedback'):
            return {'ok': True}
        if path.startswith('/c5/candidates?'):
            return {'candidates': [{'id': cid, 'approved': False} for cid in self.roots.values()]}
        if path == '/c5/knowledge':
            return {'items': [{'case_id': cid, 'index_state': 'indexed'} for cid in self.published]}
        if path.endswith('/publish'):
            self.published.add(path.split('/')[3])
            return {}
        answer = (body or {}).get('answer') or ''
        if body and body['category'] == 'knowledge_gap' and not body.get('conflicts_ack'):
            if 'chưa có thông tin' in answer:
                raise runner.ApiError(409, path, {'code': 'knowledge_conflict', 'findings': [{'relation': 'conflict'}]})
            if 'giá nhập' in answer.lower():
                raise runner.ApiError(400, path, {'code': 'not_publishable'})
            if 'HEPA' in answer and not body.get('official_fact'):
                raise runner.ApiError(400, path, {'code': 'needs_official_fact'})
        return {'approved': True}


def test_feedback_plays_the_staff_and_records_each_gate(tmp_path):
    from types import SimpleNamespace
    plan = json.loads(json.dumps(FEEDBACK))
    for item in plan['items']:
        item.update(session_id='S-' + item['case_id'], turn=1, visible_roots=['C-' + item['case_id']])
    runner.write(tmp_path/'run.json', {'stages': {'baseline': 'completed'}})
    runner.write(tmp_path/'feedback_ready.json', plan)
    runner.mark_reviewed(tmp_path/'feedback_ready.json', 'Nguyễn Văn Mai')
    api = FakeGateway(plan)
    runner.feedback_stage(SimpleNamespace(run_dir=tmp_path, apply=True), api)
    decisions = runner.read(tmp_path/'feedback_applied.json')['decisions']
    assert decisions['KG15']['gate'] == 'ok' and decisions['KG15']['action'] == 'published'
    assert decisions['KG05'] == {**decisions['KG05'], 'gate': 'conflict', 'gate_matches': True, 'action': 'dismissed_retrieval'}
    assert decisions['KG16']['gate'] == 'needs_official_fact' and decisions['KG16']['action'] == 'specialist'
    assert decisions['KG19']['gate'] == 'not_publishable' and decisions['KG19']['action'] == 'dismissed_unclear'
    assert decisions['KG10']['action'] == 'left_waiting' and decisions['KG17']['action'] == 'specialist'
    assert api.published == {'C-KG15'}
    assert '4/4' in (tmp_path/'feedback_report.md').read_text(encoding='utf-8')


def test_grouped_queue_preserves_membership_of_hidden_call():
    rows=[{'id':'child','session':'run-KG08','queue_exclusion':{'code':'grouped'},'approved':False},
          {'id':'root','session':'old','approved':False,'group':{'members':[{'id':'child'}]}}]
    assert [r['id'] for r in runner.queue_roots(rows,'run-KG08')]==['root']
    assert runner.queue_roots(rows,'unrelated')==[]


def test_published_or_excluded_rows_do_not_count_as_pending():
    assert not runner.in_queue({'published':True})
    assert not runner.in_queue({'queue_exclusion':{'code':'ai_in_data'}})
    assert not runner.in_queue({'category':'retrieval'})
    assert runner.in_queue({'category':'knowledge_gap','approved':True,'published':False})


def test_source_citations_exist_in_btc_bundle():
    for case in SUITE['cases']:
        for source in case['evidence_sources']:
            path=source.split('#')[0]
            archived=json.loads((ROOT/'eval/testsets/knowledge_gap_20/reference_sources.json').read_text(encoding='utf-8'))['files']
            assert (ROOT/path).is_file() or path in archived, path


def test_feedback_dry_run_never_calls_api(tmp_path):
    from types import SimpleNamespace
    runner.write(tmp_path/'run.json', {'stages':{'baseline':'completed'}})
    runner.write(tmp_path/'feedback_ready.json', FEEDBACK)
    class NoWrites:
        def request(self, *args, **kwargs):
            raise AssertionError('Dry-run must not call the API')
    runner.feedback_stage(SimpleNamespace(run_dir=tmp_path, apply=False), NoWrites())
    assert not (tmp_path/'feedback_applied.json').exists()
    assert runner.read(tmp_path/'feedback_ready.json')['applied'] is False


def test_unreviewed_drafts_cannot_be_sent(tmp_path):
    from types import SimpleNamespace
    import pytest
    runner.write(tmp_path/'run.json', {'stages':{'baseline':'completed'}})
    runner.write(tmp_path/'feedback_ready.json', FEEDBACK)
    with pytest.raises(RuntimeError, match='Review votes'):
        runner.feedback_stage(SimpleNamespace(run_dir=tmp_path, apply=True), None)
    assert not (tmp_path/'feedback_applied.json').exists()


def test_rerun_requires_completed_feedback(tmp_path):
    from types import SimpleNamespace
    import pytest
    original={'run_id':'test', 'suite_hash':runner.digest(SUITE), 'stages':{'baseline':'completed','feedback':'prepared_not_applied'}}
    runner.write(tmp_path/'run.json', original)
    with pytest.raises(RuntimeError, match='feedback has not completed'):
        runner.run_stage(SimpleNamespace(run_dir=tmp_path, source_root=ROOT), SimpleNamespace(base='http://unused'), SUITE, 'rerun')
    assert runner.read(tmp_path/'run.json')==original
