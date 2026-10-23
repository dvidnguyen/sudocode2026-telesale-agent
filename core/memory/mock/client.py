class MCPMemory:
    def __init__(self, client):
        self.client = client

    async def read(self, customer_id, session_id, cross_session=True):
        return await self.client.call("memory.read", dict(customer_id=customer_id, session_id=session_id, cross_session=cross_session))

    async def write(self, customer_id, session_id, writes, messages, metadata=None):
        return await self.client.call("memory.write", dict(customer_id=customer_id, session_id=session_id, writes=writes, messages=messages, metadata=metadata))

    async def end_session(self, session_id):
        return await self.client.call("memory.end_session", {"session_id": session_id})
