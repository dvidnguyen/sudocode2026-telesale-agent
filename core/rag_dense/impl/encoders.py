"""BGE-M3 dense and ColBERT encoders."""

from typing import Any

from FlagEmbedding import BGEM3FlagModel

from core.rag_dense.config import BGE_MAX_SEQ_LENGTH, BGE_MODEL_NAME
from core.rag_hybric_colbert.impl.encoders import format_chunk_text


def load_bge_model() -> BGEM3FlagModel:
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
        return_sparse=False,
        return_colbert_vecs=True,
    )
