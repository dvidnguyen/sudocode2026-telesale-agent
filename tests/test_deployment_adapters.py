"""Offline contract and parity checks. No account, external API or model downloads."""

import io
import json

import pytest

from adapters.factory import storage
from adapters.storage.documents import Documents
from adapters.storage.filesystem import Filesystem
from adapters.storage.s3 import S3
from config.providers import provider
from core.storage.contracts import Conflict


def test_defaults_validation_and_mcp_environment(monkeypatch):
    from core.mcp.servers import local_servers

    monkeypatch.delenv("VECTOR_STORE_PROVIDER", raising=False)
    assert provider("VECTOR_STORE_PROVIDER") == "qdrant_server"
    monkeypatch.setenv("VECTOR_STORE_PROVIDER", "typo")
    with pytest.raises(ValueError):
        provider("VECTOR_STORE_PROVIDER")
    monkeypatch.setenv("RAG_SERVICE_URL", "http://rag:8013")
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    servers = local_servers(knowledge=True)
    assert servers["knowledge"].env["RAG_SERVICE_URL"] == "http://rag:8013"
    assert "RAG_SERVICE_URL" not in servers["catalog"].env
    assert "OPENAI_API_KEY" not in servers["knowledge"].env


class FakeS3:
    def __init__(self):
        self.data = {}

    def get_object(self, Bucket, Key):
        from botocore.exceptions import ClientError

        if Key not in self.data:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": io.BytesIO(self.data[Key]), "ETag": "old"}

    head_object = get_object

    def put_object(self, Key, Body, Bucket, **kwargs):
        from botocore.exceptions import ClientError

        if Key.endswith("current.json"):
            if Key in self.data:
                if kwargs != {"IfMatch": "old"}:
                    raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
            else:
                assert kwargs == {"IfNoneMatch": "*"}
        self.data[Key] = Body


@pytest.mark.parametrize("key", ["../escape", "x/../x", "/x", "C:/x", "x\\y", ""])
def test_unsafe_keys(tmp_path, key):
    for store in (Filesystem(tmp_path), S3("bucket", client=FakeS3())):
        with pytest.raises(ValueError):
            store.write_bytes(key, b"no")


def test_documents_roundtrip_and_conflict(tmp_path):
    store = Filesystem(tmp_path / "volume")
    editor = Documents(tmp_path / "one", store)
    path = editor.root / "knowledge/approved/x.md"
    path.parent.mkdir(parents=True)
    path.write_text("Đổi trả", encoding="utf-8")
    editor.save()
    replica = Documents(tmp_path / "two", store)
    assert replica.restore() and replica.files() == editor.files()
    path.unlink()
    editor.save()
    with pytest.raises(Conflict):
        replica.save()
    assert replica.restore() and replica.files() == {}


def points():
    from qdrant_client import models as m

    return [
        m.PointStruct(
            id=i,
            payload={"chunk_id": f"T{i}", "text": "Đổi trả", "source_file": "a.md"},
            vector={
                "dense": v,
                "colbert": [v] * i,
                "bm25": m.SparseVector(indices=[1, i + 3], values=[0.9, 0.2]),
                "bge_sparse": m.SparseVector(indices=[42], values=[0.5]),
            },
        )
        for i, v in enumerate(([1.0, 0.0], [0.0, 1.0]), 1)
    ]


def rank(client):
    from qdrant_client import models as m
    from core.knowledge.sparse_colbert.config import COLLECTION_NAME

    result = client.query_points(
        collection_name=COLLECTION_NAME,
        using="colbert",
        query=[[0.0, 1.0]],
        prefetch=m.Prefetch(query=m.SparseVector(indices=[1], values=[1.0]), using="bm25", limit=2),
        limit=2,
        with_payload=True,
    )
    return [p.payload["chunk_id"] for p in result.points]


@pytest.mark.parametrize("kind", ["filesystem", "s3"])
def test_snapshot_ranking_refresh_conflict_and_rollback(tmp_path, kind, monkeypatch):
    from adapters.vector.qdrant_local import LocalIndex
    from adapters.vector.qdrant_server import ServerIndex
    from qdrant_client import QdrantClient

    monkeypatch.setenv("INDEX_STORAGE_PATH", str(tmp_path))
    monkeypatch.setenv("INDEX_STORAGE_PROVIDER", "filesystem")
    objects = storage("INDEX") if kind == "filesystem" else S3("test", "rag/", FakeS3())
    writer, reader = LocalIndex(objects), LocalIndex(objects)
    original = ServerIndex(QdrantClient(":memory:"))
    original.replace(points(), 17, None)
    assert writer.replace(points(), 17, None) == 2
    previous = reader.revision()
    client, avg = reader.current()
    assert avg == 17 and rank(client) == rank(original.client) == ["T2", "T1"]
    assert reader.current()[0] is client
    loaded, _ = reader.snapshots.load(previous)
    assert loaded[0].vector["bge_sparse"].indices == [42]
    writer.replace(points()[:1], 18, previous)
    assert rank(reader.current()[0]) == ["T1"]
    with pytest.raises(Conflict):
        writer.replace(points(), 19, previous)
    bad = writer.revision()
    objects.write_bytes(json.loads(bad)["version"] + "/dense.npy", b"corrupt")
    with pytest.raises(ValueError, match="Checksum"):
        LocalIndex(objects).current()
    assert rank(reader.current()[0]) == ["T1"]
    writer.activate(previous, bad)
    assert rank(reader.current()[0]) == ["T2", "T1"]


@pytest.mark.asyncio
async def test_http_retrieval_preserves_metadata_filter(monkeypatch):
    import httpx
    from core.knowledge.retriever import QdrantRetriever

    monkeypatch.setenv("RAG_TRANSPORT", "http")
    monkeypatch.setenv("RAG_SERVICE_URL", "http://rag:8013")

    def post(url, json, timeout):
        assert url == "http://rag:8013/query" and json["query"] == "đổi trả"
        rows = [
            dict(chunk_id=k, maxsim_score=12, title=k, source_file="policy.md", text=k)
            for k in ("A", "B")
        ]
        return httpx.Response(200, request=httpx.Request("POST", url), json={"rows": rows})

    monkeypatch.setattr(httpx, "post", post)
    engine = QdrantRetriever.named("sparse_colbert", meta_of=lambda: {"A": {"status": "an"}})
    assert [r["chunk_id"] for r in await engine.search("đổi trả")] == ["B"]
    assert len(await engine.raw("đổi trả", 2)) == 2


@pytest.mark.asyncio
async def test_lambda_voice(monkeypatch):
    from adapters.asr import lambda_asr
    from adapters.tts import lambda_tts
    from core.voice.config import VoiceConfig

    monkeypatch.setattr(
        lambda_asr, "invoke", lambda fn, event: dict(text="xin", asr_ms=11, audio_s=1)
    )
    assert (await lambda_asr.LambdaASR("asr").transcribe(b"wav")).text == "xin"

    class Stream:
        closed = False

        def __iter__(self):
            for buf in [b'{"statusCode":200}\0', b"\0" * 7 + b"a", b"bcd"]:
                yield {"PayloadChunk": {"Payload": buf}}
            yield {"InvokeComplete": {}}

        def close(self):
            self.closed = True

        def invoke_with_response_stream(self, FunctionName, Payload):
            assert json.loads(Payload)["rawPath"] == "/v1/audio/speech"
            return {"EventStream": self}

    stream = Stream()
    monkeypatch.setattr(lambda_tts, "lambda_client", lambda timeout: stream)
    voice = lambda_tts.LambdaTTS(VoiceConfig(), "tts")
    assert await voice.cached("xin") == b"abcd"
    assert stream.closed
    await voice.aclose()


def test_split_route_coverage():
    from gateway.api import create_app
    from infra.agent_runtime.main import app as runtime
    from infra.application_api.handler import app as admin

    def routes(app):
        return {(method, path) for path, ops in app.openapi()["paths"].items() for method in ops}

    assert routes(admin) & routes(runtime) == {("get", "/health")}
    assert routes(create_app()) == (routes(admin) | routes(runtime)) - {("get", "/ping")}
    assert not any(path.startswith("/calls") for _, path in routes(admin))


def test_lambda_rag_dispatch(monkeypatch):
    from adapters.rag import lambda_rag
    from adapters.factory import rag

    monkeypatch.setenv("RAG_TRANSPORT", "lambda")
    monkeypatch.setenv("RAG_LAMBDA_FUNCTION", "query")
    monkeypatch.setenv("INDEXER_LAMBDA_FUNCTION", "index")
    calls = []

    def invoke(fn, event, timeout):
        calls.append((fn, event, timeout))
        return {"rows": [], "points": 1, "texts": {"A": "policy"}}

    monkeypatch.setattr(lambda_rag, "invoke", invoke)
    client = rag("sparse_colbert")
    assert client.retrieve("a", 3) == []
    assert client.indexed_texts(["A"]) == {"A": "policy"}
    assert client.reindex([{"chunk_id": "A"}])["points"] == 1
    assert calls == [
        ("query", {"operation": "query", "query": "a", "top_k": 3}, 5),
        ("query", {"operation": "status", "ids": ["A"]}, 5),
        ("index", {"chunks": [{"chunk_id": "A"}]}, 600),
    ]


def test_recording_store(tmp_path, monkeypatch):
    import numpy as np
    from core.voice.stream import metrics
    from core.voice.stream.recorder import CallRecorder
    from gateway.voice_stream_routes import _save

    monkeypatch.setenv("RECORDING_STORAGE_PROVIDER", "filesystem")
    monkeypatch.setenv("RECORDING_STORAGE_PATH", str(tmp_path))
    monkeypatch.setattr(metrics, "call_metrics", lambda a, b: {"samples": len(a)})
    recorder = CallRecorder()
    recorder.add_caller(np.zeros(320, dtype=np.float32))
    _save(recorder, "test-123")
    assert len(list(tmp_path.glob("*.wav"))) == 1
    assert len(list(tmp_path.glob("*.events.jsonl"))) == 1
    assert json.loads(next(tmp_path.glob("*.metrics.json")).read_bytes())["samples"] == 320


def test_lambda_asr_decodes_wav_without_new_preprocessing(monkeypatch):
    import base64
    from infra.asr import handler
    from core.voice.asr import Heard

    class ASR:
        async def transcribe(self, wav):
            assert wav == b"pcm"
            return Heard("test", 2, 0.5)

    monkeypatch.setattr(handler, "engine", ASR)
    result = handler.handler({"wav": base64.b64encode(b"pcm").decode()})
    assert result == {"text": "test", "asr_ms": 2, "audio_s": 0.5, "error": None}


def test_llm_provider_selection(monkeypatch):
    from core.llm.factory import provider_name

    for name in ("deepseek", "openai", "vllm"):
        monkeypatch.setenv("HARNESS_PROVIDER", name)
        assert provider_name() == name
    with pytest.raises(ValueError):
        provider_name("invalid")
