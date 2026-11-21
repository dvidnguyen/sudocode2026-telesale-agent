"""Policy knowledge (RAG) for the agent.

- `retriever.py`: `Retriever` / `QdrantRetriever` and the policy docs section of the prompt; `policy__search` tool.
- `versions.py`: which policy version applies to an order date (BTC changelog).
- `sparse_colbert/`: the retriever in use: BM25 + ColBERT (BGE-M3) on Qdrant; chunk, index, evaluate.
- `chunk_meta/`: per-chunk metadata (in force / internal / hidden) and search explain for the Knowledge page.
- `rag_eval.py`: retrieval scoring per BTC's rag_eval formula, shared by every RAG variant.
"""
