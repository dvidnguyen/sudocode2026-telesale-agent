"""Knowledge base management behind the Tri thức page: a metadata layer over the BTC policy chunks
(status, effective dates, a rewrite shown instead of internal numbers, notes), the playbook and the catalog as
read-only views, and "what would the agent retrieve for this question" with reasons.

The BTC package is never edited; the chunks come from the RAG ingest (`core/knowledge/sparse_colbert/impl/chunks.jsonl`),
the metadata lives in Postgres (`kb_chunk_meta`). The agent still reads status from file names and `knowledge.RESTRICTED`
(core/agent); wiring the metadata into the retriever is the C2 hook listed in docs/specs/knowledge-page.md.
"""

from core.knowledge.chunk_meta.db import init_kb_schema
from core.knowledge.chunk_meta.store import KbStore

__all__ = ["KbStore", "init_kb_schema"]
