from adapters.aws import invoke
from adapters.rag.http import Remote
from config.providers import required


class LambdaRAG(Remote):
    def request(self, operation, body):
        if operation == "reindex":
            return invoke(required("INDEXER_LAMBDA_FUNCTION"), body, 600)
        return invoke(required("RAG_LAMBDA_FUNCTION"), dict(body, operation=operation), 5)
