"""An interrupted synthetic call is not falsely reported as final."""
from langchain_core.messages import AIMessage, HumanMessage

from core.backoffice.improve import C5Pipeline, CallIdentity
from core.memory.consolidate import ConsolidateResult


async def test_interrupted_analysis_is_pending_and_new_turn_invalidates_it(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = CallIdentity("cli", "", "", "", "", "synthetic")
    (await pipeline.start(call))
    messages = [HumanMessage("Does the item include a filter?"), AIMessage("I do not know.")]
    class EmptyModel:
        async def ainvoke(self, messages):
            return AIMessage('{"uncertain_cases":[]}')

    result = await pipeline.finish(call, messages, ConsolidateResult(open_questions_status="valid", open_questions=["Does the item include a filter?"]), model=EmptyModel(), interrupted=True)
    assert result["status"] == "pending" and result["reason"] == "interrupted"
    assert (await pipeline.mark_changed(call)) == 2
    assert (await pipeline.status(call))["candidates"] == []
    await pipeline.close()
