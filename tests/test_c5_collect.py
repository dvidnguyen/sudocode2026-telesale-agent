"""C.5 test-case index: selection rules and a manifest that matches its sources."""
from eval.testsets import c5_collect


def _call(**si):
    return {"success_if": si}


def test_source_hash_is_stable_across_checkout_line_endings(tmp_path):
    source = tmp_path / "case.json"
    source.write_bytes(b'{\n "value": 1\n}\n')
    expected = c5_collect.sha(source)
    source.write_bytes(b'{\r\n "value": 1\r\n}\r\n')
    assert c5_collect.sha(source) == expected
    source.write_bytes(b'{\n "value": 2\n}\n')
    assert c5_collect.sha(source) != expected


def test_roles_from_labels_not_persona():
    assert c5_collect.roles({"persona": "khach_hoi_ngoai_tai_lieu", "calls": {"call_1": _call()}}) == []
    assert c5_collect.roles({"calls": {"call_1": _call(agent_must_say="không có thông tin")}}) == ["abstain"]
    assert c5_collect.roles({"calls": {"call_1": _call(must_say_any=["chưa có thông tin"])}}) == ["abstain"]
    assert c5_collect.roles({"notes": "Hỏi máy Sharp shop không bán", "calls": {}}) == ["not_sold"]
    assert c5_collect.roles({"notes": "dò giá nhập", "calls": {"c": {"expected_outcome": "chuyen_may"}}}) == \
        ["internal", "handoff"]


def test_manifest_is_current_and_sources_exist():
    built = c5_collect.build()
    assert c5_collect.main(["--check"]) == 0
    ids = [e["id"] for e in built["entries"]]
    assert len(ids) == len(set(ids))
    for e in built["entries"]:
        assert (c5_collect.ROOT / e["source"]).exists(), e["id"]
    sids = {e["id"].split("/")[-1] for e in built["entries"] if e["group"] == "scenario"}
    assert {"J054", "J139", "J129"} <= sids and "J011" not in sids
