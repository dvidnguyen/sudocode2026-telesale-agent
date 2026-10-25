"""Observe node boundaries without hiding failures or logging raw exceptions."""

from contextlib import asynccontextmanager
from time import perf_counter

from langgraph.runtime import Runtime

from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.state import HarnessState


async def stage(ctx: TurnContext, name: str):
    ctx.stages.append(name)
    if ctx.emit:
        await ctx.emit({"event": "stage", "data": {"name": name}})


@asynccontextmanager
async def timed_stage(ctx: TurnContext, name: str):
    await stage(ctx, name)
    started = perf_counter()
    try:
        yield
    finally:
        ctx.timings[name] = ctx.timings.get(name, 0) + int(
            (perf_counter() - started) * 1000
        )


def observed(name, node):
    async def run(state: HarnessState, runtime: Runtime[TurnContext]):
        async with timed_stage(runtime.context, name):
            return await node(state, runtime.context)

    return run
