import httpx


class Remote:
    remote = True

    def retrieve(self, query, top_k=None):
        return self.request("query", dict(query=query, top_k=top_k))["rows"]

    def reindex(self, chunks):
        return self.request("reindex", {"chunks": chunks})

    def indexed_texts(self, ids):
        return self.request("status", {"ids": ids})["texts"]


class HTTP(Remote):
    def __init__(self, url):
        self.url = url.rstrip("/")

    def request(self, operation, body):
        response = httpx.post(
            f"{self.url}/{operation}", json=body, timeout=600 if operation == "reindex" else 5
        )
        response.raise_for_status()
        return response.json()
