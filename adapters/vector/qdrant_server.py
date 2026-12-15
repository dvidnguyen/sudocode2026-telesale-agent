from qdrant_client import QdrantClient, models
from core.knowledge.sparse_colbert.config import (
    QDRANT_URL,
    QDRANT_TIMEOUT_SECONDS,
    COLLECTION_NAME,
    BM25_VECTOR_NAME,
    DENSE_VECTOR_NAME,
    COLBERT_VECTOR_NAME,
    BGE_SPARSE_VECTOR_NAME,
)


class ServerIndex:
    def __init__(self, client=None, timeout=QDRANT_TIMEOUT_SECONDS):
        self.client = (
            client if client is not None else QdrantClient(url=QDRANT_URL, timeout=timeout)
        )

    def current(self):
        return self.client, None

    def revision(self):
        return None

    def replace(self, points, avg_len, previous):
        return upload(self.client, points)


def upload(qdrant, points):
    if qdrant.collection_exists(COLLECTION_NAME):
        qdrant.delete_collection(COLLECTION_NAME)
    qdrant.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config={
            DENSE_VECTOR_NAME: models.VectorParams(
                size=len(points[0].vector[DENSE_VECTOR_NAME]),
                distance=models.Distance.COSINE,
            ),
            COLBERT_VECTOR_NAME: models.VectorParams(
                size=len(points[0].vector[COLBERT_VECTOR_NAME][0]),
                distance=models.Distance.COSINE,
                multivector_config=models.MultiVectorConfig(
                    comparator=models.MultiVectorComparator.MAX_SIM
                ),
            ),
        },
        sparse_vectors_config={
            BM25_VECTOR_NAME: models.SparseVectorParams(
                index=models.SparseIndexParams(on_disk=False),
                modifier=models.Modifier.IDF,
            ),
            BGE_SPARSE_VECTOR_NAME: models.SparseVectorParams(
                index=models.SparseIndexParams(on_disk=False)
            ),
        },
    )

    qdrant.upload_points(
        collection_name=COLLECTION_NAME,
        points=points,
        batch_size=1,
        wait=True,
    )
    return qdrant.count(COLLECTION_NAME, exact=True).count
