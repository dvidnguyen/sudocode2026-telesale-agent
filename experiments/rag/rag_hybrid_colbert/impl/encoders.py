"""BGE-M3 dense, sparse, and ColBERT encoders."""

from typing import Any

from FlagEmbedding import BGEM3FlagModel

from experiments.rag.rag_hybrid_colbert.config import BGE_MAX_SEQ_LENGTH, BGE_MODEL_NAME


def format_chunk_text(source_note: str, title: str, text: str) -> str:
    return "\n".join(part.strip() for part in (source_note, title, text) if part.strip())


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
