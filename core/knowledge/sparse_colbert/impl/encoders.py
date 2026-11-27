"""BGE-M3 multi-vector and Vietnamese BM25 encoders."""

import logging
import re
from collections.abc import Iterable
from typing import Any

from FlagEmbedding import BGEM3FlagModel
from fastembed import SparseTextEmbedding
from huggingface_hub import snapshot_download
from pyvi import ViTokenizer

from core.knowledge.sparse_colbert.config import BGE_MAX_SEQ_LENGTH, BGE_MODEL_NAME

log = logging.getLogger(__name__)


def segment_vietnamese(text: str) -> str:
    return ViTokenizer.tokenize(text or "")


def format_chunk_text(source_note: str, title: str, text: str) -> str:
    return "\n".join(part.strip() for part in (source_note, title, text) if part.strip())


def average_segmented_length(texts: Iterable[str]) -> float:
    counts = [len(re.findall(r"\w+", segment_vietnamese(text), re.UNICODE)) for text in texts]
    return max(sum(counts) / len(counts), 1.0) if counts else 1.0


def create_bm25_encoder(avg_len: float = 256.0) -> SparseTextEmbedding:
    return SparseTextEmbedding(
        model_name="Qdrant/bm25",
        avg_len=avg_len,
        disable_stemmer=True,
        stopwords=set(),
    )


def embed_bm25_documents(encoder: SparseTextEmbedding, texts: Iterable[str]) -> list[Any]:
    return list(encoder.embed([segment_vietnamese(text) for text in texts]))


def embed_bm25_query(encoder: SparseTextEmbedding, text: str) -> Any:
    return next(encoder.query_embed([segment_vietnamese(text)]))


def load_bge_model() -> BGEM3FlagModel:
    """The cached snapshot first, without any network call; the Hub only when it is missing or incomplete."""
    try:
        return BGEM3FlagModel(snapshot_download(BGE_MODEL_NAME, local_files_only=True), use_fp16=False)
    except Exception:
        log.warning("%s not usable from the local cache; asking the Hugging Face Hub", BGE_MODEL_NAME, exc_info=True)
        return BGEM3FlagModel(BGE_MODEL_NAME, use_fp16=False)


def encode_bge(
    model: BGEM3FlagModel,
    texts: list[str],
    *,
    batch_size: int = 8,
) -> dict[str, Any]:
    return model.encode(
        texts,
        batch_size=batch_size,
        max_length=BGE_MAX_SEQ_LENGTH,
        return_dense=True,
        return_sparse=True,
        return_colbert_vecs=True,
    )


def lexical_weights_to_sparse_vector(lexical_weights: dict[Any, float]) -> dict[str, list[Any]]:
    weighted_tokens = sorted(
        ((int(token_id), float(weight)) for token_id, weight in lexical_weights.items()),
        key=lambda item: item[0],
    )
    return {
        "indices": [token_id for token_id, _ in weighted_tokens],
        "values": [weight for _, weight in weighted_tokens],
    }
