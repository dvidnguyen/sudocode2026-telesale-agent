"""Vietnamese BM25 and BGE-M3 encoders used only by rag_hybric."""
import re
from collections.abc import Iterable

from fastembed import SparseTextEmbedding
from pyvi import ViTokenizer
from sentence_transformers import SentenceTransformer


def segment_vietnamese(text: str) -> str:
    return ViTokenizer.tokenize(text or "")


def format_chunk_text(source_note: str, title: str, text: str) -> str:
    return "\n".join(part.strip() for part in (source_note, title, text) if part.strip())


def average_segmented_length(texts: Iterable[str]) -> float:
    counts = [len(re.findall(r"\w+", segment_vietnamese(text), re.UNICODE)) for text in texts]
    return max(sum(counts) / len(counts), 1.0) if counts else 1.0


def create_bm25_encoder(avg_len: float = 256.0) -> SparseTextEmbedding:
    return SparseTextEmbedding(model_name="Qdrant/bm25", avg_len=avg_len,
                               disable_stemmer=True, stopwords=set())


def embed_documents(encoder: SparseTextEmbedding, texts: Iterable[str]):
    return list(encoder.embed([segment_vietnamese(text) for text in texts]))


def embed_query(encoder: SparseTextEmbedding, text: str):
    return next(encoder.query_embed([segment_vietnamese(text)]))


def load_dense_encoder(model_name: str, max_seq_length: int) -> SentenceTransformer:
    model = SentenceTransformer(model_name)
    model.max_seq_length = max_seq_length
    return model
