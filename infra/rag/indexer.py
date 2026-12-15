"""Privileged Lambda entrypoint. Only the local HTTP server shares its query model."""


def handler(event, context=None):
    from core.knowledge.sparse_colbert.impl.indexer import reindex_chunks

    if event.get("operation") == "bootstrap":
        from adapters.factory import vector_store

        store = vector_store()
        if store.revision() is not None:
            return {"initialized": False}
        result = reindex_chunks(store=store, write_report=False, only_if_missing=True)
        if result.get("initialized") is False:
            return result
    else:
        result = reindex_chunks(chunks=event["chunks"], write_report=False)
    return {k: result[k] for k in ("collection", "points")}
