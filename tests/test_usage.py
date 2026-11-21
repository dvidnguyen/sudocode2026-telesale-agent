from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from core.observability.usage import UsageMeter, diff, of_message


def _msg(i, o, cached=0):
    return AIMessage("ok", usage_metadata={"input_tokens": i, "output_tokens": o, "total_tokens": i + o,
                                           "input_token_details": {"cache_read": cached}})


async def test_meter_picks_role_from_run_tags():
    meter = UsageMeter()
    model = GenericFakeChatModel(messages=iter([_msg(100, 10, cached=40), _msg(50, 5), _msg(7, 1)]))
    await model.with_config(tags=["reply"]).ainvoke("hi", config={"callbacks": [meter]})
    await model.ainvoke("hi", config={"callbacks": [meter], "tags": ["decider"]})
    await model.ainvoke("hi", config={"callbacks": [meter]})
    snap = meter.snapshot()
    assert snap["agent"] == {"input": 100, "output": 10, "cached": 40, "calls": 1}
    assert snap["decider"]["input"] == 50
    assert snap["other"]["calls"] == 1


def test_record_and_diff():
    meter = UsageMeter()
    before = meter.snapshot()
    meter.record("observer", of_message(_msg(30, 3)))
    meter.record("extractor", None)
    assert diff(meter.snapshot(), before) == {"observer": {"input": 30, "output": 3, "cached": 0, "calls": 1}}
    assert of_message(AIMessage("no usage")) is None


def test_cost_usd_prices_each_role_and_refuses_unknown_prices():
    from core.observability.usage import cost_usd

    m = 1_000_000
    usage = {"agent": {"input": m, "output": m, "cached": m // 2, "calls": 3},
             "observer": {"input": m, "output": 0, "cached": 0, "calls": 1}, "decider": {"input": 0, "output": 0}}
    prices = {"agent": (0.4, 1.6), "observer": (0.1, 0.4)}
    assert cost_usd(usage, prices) == 2.1  # cached at the input price: no invented discount
    assert cost_usd(usage, prices, cached_price={"agent": 0.1}) == 1.95
    assert cost_usd(usage, {"agent": (0.4, 1.6)}) is None  # observer ran without a price
    assert cost_usd({}, {}) == 0.0
