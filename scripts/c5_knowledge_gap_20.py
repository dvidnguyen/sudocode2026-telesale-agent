"""Three-stage, resumable live API benchmark of the C.5 knowledge-gap review queue.

baseline sends 20 calls. feedback is a dry run unless --apply is supplied and drafts
have been reviewed. rerun requires completed feedback and creates fresh sessions.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import os
import hashlib
import json
from pathlib import Path
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / 'eval/testsets/knowledge_gap_20'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class API:
    def __init__(self, base):
        self.base = base.rstrip('/')

    def request(self, path, body=None, method=None, stream=False):
        req = Request(self.base + path, None if body is None else json.dumps(body, ensure_ascii=False).encode(),
                      {'Content-Type': 'application/json', 'Cache-Control': 'no-cache'}, method=method)
        try:
            with urlopen(req, timeout=240) as response:
                if stream:
                    events = []
                    for line in response:
                        text = line.decode('utf-8').strip()
                        if text.startswith('data:'):
                            event = json.loads(text[5:].strip())
                            if event.get('error'):
                                raise RuntimeError(str(event['error']))
                            if event.get('done'):
                                events.append(event)
                    if not events:
                        raise RuntimeError('No final SSE done event. Inspect the stored turn before retrying.')
                    return events[-1]
                return json.load(response)
        except HTTPError as exc:
            detail = exc.read().decode('utf-8', errors='replace')
            raise RuntimeError(f'HTTP {exc.code} {path}: {detail[:500]}') from exc

    def call(self, session):
        try:
            return self.request('/calls/' + session)
        except RuntimeError as exc:
            if str(exc).startswith('HTTP 404 '):
                return None
            raise


def in_queue(row):
    advice = row.get('category') in ('retrieval', 'tool') or (
        (row.get('queue_exclusion') or {}).get('code', '').startswith('ai_') and 'wrong_reply' in row.get('ai_tags', []))
    waiting = not row.get('published') and (not row.get('approved') or row.get('category') == 'knowledge_gap')
    return waiting and not advice and not row.get('queue_exclusion')


def queue_roots(rows, session):
    owned = {r['id'] for r in rows if r.get('session') == session}
    return [r for r in rows if in_queue(r) and
            ({r['id']} | {m['id'] for m in (r.get('group') or {}).get('members', [])}) & owned]


def snapshot(api, folder, suffix):
    results = {}
    for key, endpoint in {'runtime': '/runtime', 'rules': '/c5/rules', 'knowledge': '/c5/knowledge',
                          'candidates': '/c5/candidates?scope=all&limit=500'}.items():
        results[key] = api.request(endpoint)
        write(folder / f'{key}_{suffix}.json', results[key])
    if results['candidates']['total'] > len(results['candidates']['candidates']):
        raise RuntimeError('Candidate list is truncated. Increase pagination support before reporting coverage.')
    return results


def audit(source_root, folder):
    paths = list((source_root / 'BTC-Data-Vong1-TEAMS/catalog').glob('*'))
    paths += list((source_root / 'BTC-Data-Vong1-TEAMS/policy').glob('*.md'))
    paths += list((source_root / 'knowledge/approved').glob('*.md'))
    paths += [source_root / 'config/c5_raise_rules.json']
    manifest = [{'path': str(p.relative_to(source_root)).replace('\\', '/'),
                 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(paths) if p.is_file()]
    write(folder / 'source_manifest.json', {'root': str(source_root), 'files': manifest, 'hash': digest(manifest)})
    return manifest


def execute_call(api, case, session, path):
    state = read(path) if path.exists() else {'case_id': case['id'], 'session_id': session}
    info = api.call(session)
    if info is None:
        state['phase'] = 'starting'
        write(path, state)
        api.request('/calls', {'identity': {'zalo_id': 'synthetic-' + session}, 'session_id': session, 'on': '2026-10-15', 'channel': 'zalo_oa'})
        info = api.call(session)
    actual = info['turns']
    if len(actual) > len(case['turns']) or any(t['customer_text'] != case['turns'][i] for i, t in enumerate(actual)):
        raise RuntimeError('Existing session does not match the scripted call. Refusing to append.')
    if state.get('phase') == 'turn_in_flight' and len(actual) < state.get('requested_turn', 0):
        raise RuntimeError('Previous turn completion is uncertain. Inspect the live session before resuming.')
    for n in range(len(actual), len(case['turns'])):
        state.update(phase='turn_in_flight', requested_turn=n+1)
        write(path, state)
        api.request(f'/calls/{session}/turns', {'text': case['turns'][n]}, stream=True)
        info = api.call(session)
        if len(info['turns']) != n+1:
            raise RuntimeError('Stored turn count differs from completed SSE response.')
        state.update(phase='turn_saved', turns=info['turns'])
        write(path, state)
    if not info.get('ended'):
        if state.get('phase') == 'end_in_flight':
            raise RuntimeError('Previous end_call is uncertain. Inspect the live session before resuming.')
        state['phase'] = 'end_in_flight'
        write(path, state)
        state['end'] = api.request(f'/calls/{session}/end', {}, 'POST')
    info = api.call(session)
    state.update(phase='completed', turns=info['turns'], result=info.get('result'), completed_at=datetime.now(timezone.utc).isoformat())
    write(path, state)
    return state


def report(suite, states, rows, stage):
    results = []
    for case, state in zip(suite['cases'], states):
        roots = queue_roots(rows, state['session_id'])
        owned = [r for r in rows if r.get('session') == state['session_id']]
        expected = case['expected_raise_before'] if stage == 'baseline' else case['expected_raise_after']
        results.append({'case_id': case['id'], 'session_id': state['session_id'], 'title': case['title'],
            'expected_raise': expected, 'observed_in_queue': bool(roots), 'detection_matches_expectation': bool(roots) == expected,
            'visible_roots': [r['id'] for r in roots], 'owned_candidate_ids': [r['id'] for r in owned],
            'expected_topic': case['topic'], 'observed_topics': [r.get('topic') for r in roots],
            'exclusions': [{'id': r['id'], 'exclusion': r.get('queue_exclusion'), 'judgement': r.get('ai_judgement')} for r in owned],
            'expected_behavior': case['expected_behavior'], 'answer': state['turns'][case['target_turn']-1]['agent_text'],
            'answer_verdict': 'pending_human_review', 'c5_result': (state.get('result') or {}).get('c5')})
    byid = {r['case_id']: r for r in results}
    duplicates = set(byid['KG07']['visible_roots']) & set(byid['KG08']['visible_roots'])
    return {'stage': stage, 'scope': 'Cần xử lý only', 'label_source': suite['label_source'],
        'calls': results, 'detection_matches': sum(r['detection_matches_expectation'] for r in results),
        'false_positive_calls': [r['case_id'] for r in results if r['observed_in_queue'] and not r['expected_raise']],
        'missed_gap_calls': [r['case_id'] for r in results if not r['observed_in_queue'] and r['expected_raise']],
        'duplicate_pair_shared_roots': sorted(duplicates), 'answer_quality': 'not scored; needs human review'}


def markdown(result):
    lines = ['# Knowledge Gap 20 — ' + result['stage'], '',
        'Phạm vi là hàng đợi Cần xử lý. Kỳ vọng do kiểm kê repository, chưa phải nhãn đánh giá độc lập.',
        'Chất lượng câu trả lời đang chờ người xem, không suy ra từ việc có hoặc không có candidate.', '',
        f"Khớp kỳ vọng raise ở {result['detection_matches']}/20 cuộc.",
        f"Raise ngoài kỳ vọng: {', '.join(result['false_positive_calls']) or 'không' }.",
        f"Thiếu ca cần raise: {', '.join(result['missed_gap_calls']) or 'không'}.", '',
        '| Ca | Nội dung | Kỳ vọng raise | Có trong Cần xử lý |', '|---|---|---|---|']
    for row in result['calls']:
        lines.append(f"| {row['case_id']} | {row['title']} | {row['expected_raise']} | {row['observed_in_queue']} |")
    for row in result['calls']:
        lines += ['', '## ' + row['case_id'] + ' · ' + row['title'], '', row['expected_behavior'], '',
                  'Agent trả lời', '', row['answer'], '', '[Mở hội thoại ' + row['case_id'] + '](http://localhost:3000/conversations?session=' + row['session_id'] + ')',
                  '', 'Candidate đang hiển thị ' + (', '.join(row['visible_roots']) or 'không'),
                  '', 'Nhãn chất lượng câu trả lời đang chờ người duyệt.']
    return '\n'.join(lines) + '\n'


def run_stage(args, api, suite, stage):
    folder = args.run_dir / stage
    folder.mkdir(parents=True, exist_ok=True)
    meta_path = args.run_dir / 'run.json'
    meta = read(meta_path) if meta_path.exists() else {'run_id': datetime.now().strftime('%Y%m%d%H%M%S'),
        'suite_hash': digest(suite), 'api': api.base, 'stages': {}, 'source_root': str(args.source_root)}
    if meta['suite_hash'] != digest(suite):
        raise RuntimeError('Suite changed since this run was started.')
    if stage == 'rerun' and meta['stages'].get('feedback') != 'completed':
        raise RuntimeError('Stage 2 feedback has not completed. No rerun started.')
    if meta['stages'].get(stage) == 'completed':
        print('This stage is already completed. Its snapshots are preserved.')
        return
    meta['stages'][stage] = 'running'; write(meta_path, meta)
    before = snapshot(api, folder, 'before') if not (folder/'runtime_before.json').exists() else {
        key: read(folder/f'{key}_before.json') for key in ('runtime','rules','knowledge','candidates')}
    manifest = audit(args.source_root, folder) if not (folder/'source_manifest.json').exists() else read(folder/'source_manifest.json')['files']
    states = []
    for case in suite['cases']:
        session = f"KG20-{meta['run_id']}-{'S1' if stage == 'baseline' else 'S3'}-{case['id']}"
        path = folder/(case['id']+'.json')
        state = execute_call(api, case, session, path)
        states.append(state)
        print(f"{stage} {len(states):02}/20 {case['id']} stored {len(state['turns'])} turns; C5={(state.get('result') or {}).get('c5',{}).get('status')}", flush=True)
    # End-call judging runs in the gateway background. Wait for the observable queue to settle.
    previous, stable = None, 0
    for _ in range(18):
        rows = api.request('/c5/candidates?scope=all&limit=500')
        signature = digest(rows)
        stable = stable+1 if signature == previous else 0
        previous = signature
        if stable >= 3:
            break
        time.sleep(5)
    after = snapshot(api, folder, 'after')
    after_manifest = audit(args.source_root, folder / 'after_sources')
    cross_stage_drift = False
    if stage == 'rerun':
        original_runtime = read(args.run_dir/'baseline/runtime_before.json')['runtime']
        original_rules = read(args.run_dir/'baseline/rules_before.json')
        original_sources = read(args.run_dir/'baseline/source_manifest.json')['files']
        approved = read(args.run_dir/'feedback_applied.json')['clusters']
        permitted = {'knowledge/approved/' + x['case_id'] + '.md' for x in approved.values()}
        stable_old = [x for x in original_sources if x['path'] not in permitted]
        stable_new = [x for x in manifest if x['path'] not in permitted]
        cross_stage_drift = (original_runtime != before['runtime']['runtime'] or original_rules != before['rules'] or stable_old != stable_new)
    drift = cross_stage_drift or (before['runtime']['runtime'] != after['runtime']['runtime'] or before['rules'] != after['rules'] or manifest != after_manifest)
    result = report(suite, states, after['candidates']['candidates'], stage)
    result['configuration_drift'] = drift
    result['historically_covered_calls'] = [r['case_id'] for r in result['calls'] if any((e['exclusion'] or {}).get('code') == 'covered' for e in r['exclusions'])]
    result['topic_disagreements'] = [r['case_id'] for r in result['calls'] if r['expected_raise'] and r['observed_in_queue'] and r['expected_topic'] not in r['observed_topics']]
    write(folder/'report.json', result)
    if not (folder/'answer_review.json').exists():
        write(folder/'answer_review.json', {'reviewer':'', 'items':[
            {'case_id':r['case_id'], 'verdict':'pending', 'notes':'', 'expected':r['expected_behavior'], 'observed':r['answer']}
            for r in result['calls']]})
    (folder/'report.md').write_text(markdown(result), encoding='utf-8')
    if stage == 'baseline':
        templates = read(SUITE/'feedback_drafts.json')
        for item, outcome in zip(templates['items'], result['calls']):
            item.update(session_id=outcome['session_id'], turn=next(c['target_turn'] for c in suite['cases'] if c['id']==item['case_id']),
                        candidate_ids=outcome['owned_candidate_ids'], visible_roots=outcome['visible_roots'], observed_answer=outcome['answer'])
        write(args.run_dir/'feedback_ready.json', templates)
    else:
        original = read(args.run_dir/'baseline/report.json')
        write(args.run_dir/'comparison.json', {'before': original, 'after': result,
            'note': 'Compare retrieval evidence and manual answer verdicts before claiming better advice.'})
        lines=['# So sánh ba giai đoạn', '', '| Ca | Trong hàng đợi trước | Trong hàng đợi sau |', '|---|---|---|']
        for a,b in zip(original['calls'],result['calls']):
            lines.append(f"| {a['case_id']} | {a['observed_in_queue']} | {b['observed_in_queue']} |")
        lines+=['', 'Giảm raise lặp, đóng ca đã có đáp án và thay đổi chất lượng trả lời cần đánh giá riêng.',
                'Xem answer_review.json của hai vòng để ghi nhận đúng/sai/chưa đủ căn cứ trước khi kết luận cải thiện.']
        (args.run_dir/'comparison.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    meta['stages'][stage] = 'invalid_drift' if drift else 'completed'
    write(meta_path, meta)
    print('Report',folder/'report.md', 'configuration drift',drift, flush=True)


def feedback_stage(args, api):
    meta = read(args.run_dir/'run.json')
    if meta['stages'].get('baseline') != 'completed':
        raise RuntimeError('Baseline is not completed.')
    plan = read(args.run_dir/'feedback_ready.json')
    if not args.apply:
        print('DRY RUN: no feedback, review, publish or RAG update sent. Review feedback_ready.json first.')
        return
    if not all((item.get('reviewed') or item['human_reviewed']) and (not item['publish_document'] or item.get('document_reviewed')) for item in plan['items']):
        raise RuntimeError('Review votes and document drafts in feedback_ready.json before --apply.')
    logpath = args.run_dir/'feedback_applied.json'
    log = read(logpath) if logpath.exists() else {'items': {}, 'clusters': {}}
    suite = read(SUITE/'scenarios.json')
    meta['stages']['feedback']='running';write(args.run_dir/'run.json',meta)
    for item in plan['items']:
        if item['case_id'] not in log['items']:
            body = {k:item[k] for k in ('vote','reason','note','create_gap','topic')}
            body['question'] = next(c['turns'][c['target_turn']-1] for c in suite['cases'] if c['id']==item['case_id'])
            response = api.request(f"/calls/{item['session_id']}/turns/{item['turn']}/feedback",body,'POST')
            log['items'][item['case_id']] = response;write(logpath,log)
        if item.get('review_decision') == 'close_if_queued':
            closed = log.setdefault('closed', [])
            for cid in item.get('visible_roots', []):
                if cid not in closed:
                    existing = next(r for r in api.request('/c5/candidates?scope=all&limit=500')['candidates'] if r['id'] == cid)
                    if existing['approved']:
                        if existing['category'] != 'unclear':
                            raise RuntimeError('Candidate already has a different review decision. Inspect before closing.')
                        closed.append(cid);write(logpath,log)
                        continue
                    api.request(f'/c5/candidates/{cid}/review', {'category':'unclear', 'rationale':item['note']}, 'POST')
                    closed.append(cid);write(logpath,log)
        if item['publish_document'] and item['cluster'] not in log['clusters']:
            vote = log['items'][item['case_id']]
            cid = next(iter(item.get('visible_roots', [])), None) or vote.get('proposed_case_id')
            if not cid:
                raise RuntimeError('Feedback did not return a candidate id for publication.')
            details = api.request('/c5/candidates?scope=all&limit=500')['candidates']
            candidate = next(r for r in details if r['id']==cid)
            if candidate['approved'] and candidate.get('answer') != item['document_draft']:
                raise RuntimeError('Existing approved content differs from this draft. Inspect it before publishing.')
            if not candidate['approved']:
                api.request(f'/c5/candidates/{cid}/review',{'category':'knowledge_gap','rationale':'Kiểm kê tài liệu, xác nhận giới hạn thông tin; không tạo thông số mới.',
                    'answer':item['document_draft'],'source':item['source']},'POST')
            indexed = api.request('/c5/knowledge')['items']
            entry = next((e for e in indexed if e['case_id']==cid),None)
            if not entry:
                api.request(f'/c5/candidates/{cid}/publish',{},'POST')
            indexed = api.request('/c5/knowledge')['items']
            entry = next((e for e in indexed if e['case_id']==cid),None)
            if not entry or entry['index_state']!='indexed':
                raise RuntimeError('Publication not yet verified indexed. Inspect the document before retrying.')
            log['clusters'][item['cluster']] = {'case_id':cid,'index_state':entry['index_state']};write(logpath,log)
    meta['stages']['feedback']='completed';write(args.run_dir/'run.json',meta)
    plan['applied']=True;write(args.run_dir/'feedback_ready.json',plan)
    print('Feedback and reviewed documents applied; RAG index verified.')


@contextmanager
def run_lock(folder):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'runner.lock'
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise RuntimeError('A run lease already exists. Verify its PID before removing a stale lease: ' + str(path)) from exc
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        path.unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['baseline','feedback','rerun'])
    parser.add_argument('--api',default='http://127.0.0.1:8000')
    parser.add_argument('--run-dir',type=Path,required=True)
    parser.add_argument('--source-root',type=Path,default=ROOT)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    suite=read(SUITE/'scenarios.json');api=API(args.api)
    with run_lock(args.run_dir):
        if args.stage=='feedback':feedback_stage(args,api)
        else:run_stage(args,api,suite,args.stage)


if __name__=='__main__':main()
