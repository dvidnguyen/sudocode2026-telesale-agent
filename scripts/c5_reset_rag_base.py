"""Back up and rebuild the running worktree's RAG from original BTC policy files.

The API must be stopped before --apply. Documents are archived, not discarded.
Call history, feedback and experiment reports remain available.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str)+'\n',encoding='utf-8')


def bounded(path, parent):
    resolved=path.resolve()
    if not resolved.is_relative_to(parent.resolve()):
        raise ValueError('Path escapes its named root: '+str(resolved))
    return resolved


def backup(root, destination, uri, container):
    destination.mkdir(parents=True,exist_ok=False)
    for rel in ('knowledge/approved','eval/testsets/knowledge_regression'):
        shutil.copytree(root/rel,destination/'source'/rel)
    chunks=root/'core/knowledge/sparse_colbert/impl/chunks.jsonl'
    shutil.copy2(chunks,destination/'chunks.jsonl')
    with (destination/'postgres.dump').open('wb') as output:
        subprocess.run(['docker','exec',container,'pg_dump','-U','telesale','-d','telesale','-Fc'],stdout=output,check=True)
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(uri,row_factory=dict_row) as conn:
        save(destination/'kb_metadata.json',conn.execute('SELECT * FROM public.kb_chunk_meta').fetchall())
    req=Request('http://127.0.0.1:6333/collections/telesale_policy_sparse_colbert/snapshots',data=b'',method='POST')
    snap=json.load(urlopen(req,timeout=120))['result']
    save(destination/'qdrant_snapshot.json',snap)
    with urlopen('http://127.0.0.1:6333/collections/telesale_policy_sparse_colbert/snapshots/'+snap['name'],timeout=120) as response,(destination/'qdrant.snapshot').open('wb') as output:
        shutil.copyfileobj(response,output)
    save(destination/'manifest.json',{'source_root':str(root),'files':[
        {'path':str(p.relative_to(destination)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
        for p in destination.rglob('*') if p.is_file()]})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--backup-dir',type=Path,required=True)
    parser.add_argument('--run-dir',type=Path)
    parser.add_argument('--pg-container',default='telesale-c5-pg18')
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    root=args.source_root.resolve()
    sys.path.insert(0,str(root))
    from config.env import load_env_file,optional_env
    load_env_file(root/'.env')
    from config.providers import provider
    if (provider("VECTOR_STORE_PROVIDER") != "qdrant_server" or provider("RAG_TRANSPORT") != "inprocess"
            or provider("DOCUMENT_STORAGE_PROVIDER") != "filesystem"
            or optional_env("QDRANT_URL", "http://localhost:6333") not in ("http://localhost:6333", "http://127.0.0.1:6333")):
        parser.error("This reset only supports the original local Qdrant server.")
    from core.knowledge.sparse_colbert.impl.ingest import parse_markdown,ingest_chunks
    original=[]
    for p in sorted((root/'BTC-Data-Vong1-TEAMS/policy').glob('*.md')):
        original.extend(parse_markdown(p)[0])
    expected={d['chunk_id']:d for d in original}
    if not expected or any(k.startswith('TEAMGAP-') for k in expected):
        raise RuntimeError('Original policy corpus did not validate.')
    approved=root/'knowledge/approved'
    docs=[bounded(p,approved) for p in approved.rglob('*.md')]
    if any(not re.fullmatch(r'[A-Za-z0-9]{1,32}',p.stem) for p in docs):
        raise RuntimeError('A supplemental filename is not a managed C.5 case id.')
    plan={'base_chunks':len(expected),'documents_to_archive':[str(p) for p in docs],
          'backup_dir':str(args.backup_dir.resolve()),'preserves':'calls, feedback, evaluation reports'}
    print(json.dumps(plan,ensure_ascii=True),flush=True)
    if not args.apply:
        return
    try:
        urlopen('http://127.0.0.1:8000/health',timeout=2)
    except URLError:
        pass
    else:
        raise RuntimeError('Stop the API before resetting the shared index.')
    uri=optional_env('HARNESS_POSTGRES_URI','')
    destination=args.backup_dir.resolve()
    if destination.is_relative_to(approved.resolve()):
        raise ValueError('Backup must be outside the ingestion directory.')
    backup(root,destination,uri,args.pg_container)
    save(destination/'reset_state.json',{'phase':'backup_completed','plan':plan})
    import psycopg
    from psycopg import sql
    from core.knowledge.chunk_meta.store import seed_meta
    schema=optional_env('C5_POSTGRES_SCHEMA','c5')
    ids=[p.stem for p in docs]
    moved=[]
    try:
        with psycopg.connect(uri) as conn:
            conn.execute(sql.SQL('SET LOCAL search_path TO {}, public').format(sql.Identifier(schema)))
            conn.execute('SELECT pg_advisory_xact_lock(78203394)')
            conn.execute('UPDATE gaps SET approved=0, category=NULL, rationale=NULL, reviewer=NULL, answer=NULL, source=NULL WHERE id=ANY(%s)',(ids,))
            # Undo only the benchmark's no-document review decisions, using its saved baseline rows.
            if args.run_dir and (args.run_dir/'feedback_applied.json').exists():
                runlog=json.loads((args.run_dir/'feedback_applied.json').read_text(encoding='utf-8'))
                before=json.loads((args.run_dir/'backups/before_state2/candidates.json').read_text(encoding='utf-8'))
                old={c['id']:c for c in before['candidates']}
                for cid in runlog.get('closed',[]):
                    if cid in old:
                        r=old[cid]
                        conn.execute('UPDATE gaps SET approved=%s,category=%s,rationale=%s,reviewer=%s,answer=%s,source=%s WHERE id=%s',
                            (int(r['approved']),r['category'],r['rationale'],r['reviewer'],r['answer'],r['source'],cid))
            conn.execute('DELETE FROM public.c5_knowledge_tests WHERE case_id=ANY(%s)',(ids,))
            conn.execute("DELETE FROM public.kb_chunk_meta WHERE starts_with(chunk_id,'TEAMGAP-')")
            conn.execute("DELETE FROM public.c5_gap_verdicts WHERE verdict='known_unknown' OR rule='S-KNOWN' OR starts_with(COALESCE(source_ref,''),'TEAMGAP-')")
            for d in original:
                m=seed_meta(d)
                conn.execute('INSERT INTO public.kb_chunk_meta (chunk_id,status,effective_from,effective_to,rewrite_text,note,source,updated_by) VALUES (%s,%s,%s,%s,%s,%s,\'seed\',\'BTC-base-reset\') ON CONFLICT(chunk_id) DO UPDATE SET status=EXCLUDED.status,effective_from=EXCLUDED.effective_from,effective_to=EXCLUDED.effective_to,rewrite_text=EXCLUDED.rewrite_text,note=EXCLUDED.note,source=EXCLUDED.source,updated_by=EXCLUDED.updated_by,updated_at=now()',
                    (d['chunk_id'],m['status'],m['effective_from'],m['effective_to'],m['rewrite_text'],m['note']))
            for document in docs:
                for source,scope in ((document,approved),(root/'eval/testsets/knowledge_regression'/f'{document.stem}.json',root/'eval/testsets/knowledge_regression')):
                    if source.exists():
                        source=bounded(source,scope)
                        target=bounded(destination/'removed'/source.relative_to(root),destination)
                        target.parent.mkdir(parents=True,exist_ok=True)
                        shutil.move(str(source),str(target));moved.append((source,target))
    except BaseException:
        for source,target in reversed(moved):
            if target.exists():shutil.move(str(target),str(source))
        raise
    save(destination/'reset_state.json',{'phase':'sources_and_metadata_reset','plan':plan})
    ingest_chunks(write_report=False)
    from core.knowledge.sparse_colbert.impl.indexer import reindex_chunks
    result=reindex_chunks(write_report=False)
    from qdrant_client import QdrantClient
    client=QdrantClient(url='http://127.0.0.1:6333')
    points,offset=client.scroll(collection_name='telesale_policy_sparse_colbert',limit=256,with_payload=True,with_vectors=False)
    if offset is not None:
        raise RuntimeError('Base corpus is larger than verification page size.')
    observed={p.payload['chunk_id']:p.payload for p in points}
    if observed.keys()!=expected.keys() or any(observed[k]['text']!=expected[k]['text'] for k in expected):
        raise RuntimeError('Rebuilt index differs from original BTC policy content.')
    if any(approved.rglob('*.md')):
        raise RuntimeError('A supplemental document appeared during reset.')
    save(destination/'reset_state.json',{'phase':'verified','base_chunks':len(expected),'teamgap_chunks':0,
                                         'archived_documents':ids,'index_result':result})
    print('Verified original BTC RAG:',len(expected),'chunks, zero TEAMGAP chunks.',flush=True)


if __name__=='__main__':main()
