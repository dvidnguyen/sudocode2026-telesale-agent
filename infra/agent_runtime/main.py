from gateway.api import create_app
from config.providers import provider
from config.cloud import configure
from infra.agent_runtime.websocket import router

configure(runtime=True)
app = create_app(runtime_only=True)
if provider("DEPLOYMENT_MODE") == "aws":
    from infra.agent_runtime.invocations import audio, router as aws_router

    app.include_router(aws_router)
    app.websocket("/ws")(audio)
else:
    app.include_router(router)


@app.get("/ping")
async def ping():
    return {"status": "Healthy"}
