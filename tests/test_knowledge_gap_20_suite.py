"""Dataset and reporting invariants for the three-stage knowledge-gap benchmark."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('kg20', ROOT/'scripts/c5_knowledge_gap_20.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
SUITE = json.loads((ROOT/'eval/testsets/knowledge_gap_20/scenarios.json').read_text(encoding='utf-8'))
FEEDBACK = json.loads((ROOT/'eval/testsets/knowledge_gap_20/feedback_drafts.json').read_text(encoding='utf-8'))


def test_twenty_unique_calls_with_grounded_expectations():
    cases=SUITE['cases']
    assert len(cases)==20
    assert len({c['id'] for c in cases})==20
    assert all(c['evidence_sources'] and 1 <= c['target_turn'] <= len(c['turns']) for c in cases)
    assert {c['topic'] for c in cases} >= {'product','price','policy','health'}
    assert sum(c['expected_raise_before'] for c in cases)==12


def test_all_feedback_stays_unapplied_and_requires_review():
    assert FEEDBACK['applied'] is False
    assert len(FEEDBACK['items'])==20
    assert not any(f['human_reviewed'] or f['document_reviewed'] for f in FEEDBACK['items'])
    assert all(not f['publish_document'] for f in FEEDBACK['items'] if f['topic']=='health')


def test_duplicate_wordings_share_one_feedback_document_cluster():
    cases={c['id']:c for c in SUITE['cases']}
    assert cases['KG07']['turns'] != cases['KG08']['turns']
    assert cases['KG07']['cluster']==cases['KG08']['cluster']
    plans={p['case_id']:p for p in FEEDBACK['items']}
    assert plans['KG07']['document_draft']==plans['KG08']['document_draft']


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
