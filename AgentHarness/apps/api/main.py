from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse

from AgentHarness.core.harness.interface import ChatRequest, ChatResponse, RequestConflict
from AgentHarness.apps.bootstrap import create_service


def create_app(provider=None, output_dir="outputs/harness", service=None):
    @asynccontextmanager
    async def lifespan(app):
        if service is not None:
            app.state.harness = service
            yield
        else:
            async with create_service(provider, output_dir) as current:
                app.state.harness = current
                yield

    app = FastAPI(title="Huy telesale harness MVP", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, exc):
        # Default validation errors include the original request, including PII.
        return JSONResponse(status_code=422, content={"detail": [{"loc": list(e["loc"]), "type": e["type"], "msg": "Invalid request field"} for e in exc.errors()]})

    @app.get("/health")
    async def health():
        return {"ok": True, "memory": "mock", "rag": "mock", "model": app.state.harness.llm.model}

    @app.post("/v1/chat", response_model=ChatResponse)
    async def chat(request: ChatRequest):
        try:
            return await app.state.harness.chat(request)
        except RequestConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from None

    @app.post("/v1/chat/stream")
    async def stream(request: ChatRequest):
        async def events():
            queue = asyncio.Queue()
            async def emit(event):
                await queue.put(event)
            async def run():
                try:
                    result = await app.state.harness.chat(request, emit)
                    await queue.put({"event": "done", "data": result.model_dump(mode="json")})
                except RequestConflict:
                    await queue.put({"event": "error", "data": {"code": "request_conflict"}})
                except Exception:
                    await queue.put({"event": "error", "data": {"code": "internal_error"}})
                finally:
                    await queue.put(None)
            task = asyncio.create_task(run())
            try:
                while True:
                    event = await queue.get()
                    if event is None:
                        break
                    yield f"event: {event['event']}\ndata: {json.dumps(event['data'], ensure_ascii=False)}\n\n"
            finally:
                # Finish any started side effect and trace even if client disconnects.
                if not task.done():
                    await asyncio.shield(task)
        return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    @app.post("/v1/sessions/{session_id}/end")
    async def end(session_id: str):
        return await app.state.harness.end_session(session_id)

    return app


app = create_app()


def main():
    import uvicorn
    uvicorn.run("AgentHarness.apps.api.main:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
