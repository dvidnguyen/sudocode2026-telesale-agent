"""The reference agent's made-up SKUs reach the real catalog item; a category in words gets BTC's own answer."""
from simulator.agent_tools import AgentToolRunner
from simulator.context_loader import load_mock_tools, resolve_source_root


def test_made_up_sku_resolves_and_word_category_gets_btcs_result():
    runner = AgentToolRunner(load_mock_tools(resolve_source_root()), "2026-10-18")
    assert runner.resolve_sku("SKU-AF-XM45") == "SKU-AF-XM"
    assert runner.resolve_sku("SKU-SN-RUN2PRO-43-DEN") == "SKU-SN-RUN2-43-DEN"
    assert runner.resolve_sku("SKU-XYZ") == "SKU-XYZ"  # nothing close: left for the tool's unknown_sku
    # no hidden retry: the recorded call must replay on BTC's mock (simulator/replay.py)
    found = runner.call("catalog.search", {"query": "Xiaomi 4.5L nồi chiên không dầu", "category": "nồi chiên không dầu"})
    assert found.result["items"] == []
    found = runner.call("catalog.search", {"query": "Xiaomi", "category": "gia-dung/noi-chien"})
    assert [i["sku"] for i in found.result["items"]] == ["SKU-AF-XM"]
    quote = runner.call("pricing.get_quote", {"sku": "SKU-SN-RUN2PRO-43-DEN"})
    assert quote.args["sku"] == "SKU-SN-RUN2-43-DEN" and quote.result["final_price_vnd"] == 1740000
