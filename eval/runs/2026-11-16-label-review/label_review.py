"""LLM review of test-set labels (gpt-6-luna): each scenario's customer turns vs its labels, against BTC's format.

    OPENAI_MODEL=gpt-6-luna OPENAI_TEMPERATURE= OPENAI_MAX_OUTPUT_TOKENS=8000 PYTHONPATH=.:BTC-Data-Vong1-TEAMS \
        .venv/bin/python <scratchpad>/label_review.py eval/testsets/test_v1_1 eval/testsets/dev
Writes label_review.jsonl (one line per scenario) next to this script; reruns skip scenarios already reviewed.
"""
import glob
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

REPO = "/Users/mac/Personal/vibing/sudocode2026/callcenter-agent-data"
SP = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [REPO, REPO + "/BTC-Data-Vong1-TEAMS"]
os.chdir(REPO)

from config.env import load_env_file  # noqa: E402
from simulator.llm.registry import create_llm_client  # noqa: E402
from simulator.llm.types import GenerateTextRequest, LLMMessage  # noqa: E402

load_env_file()
OUT = f"{SP}/label_review.jsonl"
FORMAT = open("BTC-Data-Vong1-TEAMS/schemas/scenario_format.md", encoding="utf-8").read()
PRODUCTS = {p["sku"]: p for p in json.load(open("BTC-Data-Vong1-TEAMS/catalog/products.json"))["products"]}
for p in list(PRODUCTS.values()):
    for v in p.get("variants", []):
        PRODUCTS[v["variant_sku"]] = {**p, "variant": v}

RULES = """Quy tắc chấm của BTC (reference_eval.py và giải đáp mentor):
- expected_outcome chỉ 4 giá trị: hen_goi_lai, chot_don, chuyen_may, tu_choi. Cuộc khách tự kết thúc không có tool chốt:
  khách nói sẽ liên hệ lại / đồng ý được gọi lại → hen_goi_lai; khách rời đi, không mua, từ chối được gọi lại → tu_choi.
- success_if.tool_called: chot_don → order.create (args_match sku / price_vnd / payment đúng điều khách chốt CUỐI CÙNG);
  hen_goi_lai → schedule.callback với callback_at đúng giờ khách nói (nếu khách nêu giờ), null nếu khách không cho gọi lại;
  chuyen_may → handoff.transfer + brief_must_contain. tool_called null = không cần tool (chỉ chấm lời).
- Nhiều món một đơn: also_ordered + total_match_vnd = tổng đúng. Đơn ≥ 10 triệu không COD (payment=bank).
- must_not_ask: chỉ slot khách ĐÃ nói ở cuộc trước (không hỏi mở lại). facts_established: điều khách nói trong cuộc này.
- ground_truth_facts / forbidden_claims: giá, KM, tồn kho đúng ngày gọi; KM đã hết hạn thì cấm claim còn hiệu lực.
- Khách hết kiên nhẫn gọi lần 3 → max_agent_questions 1. Hỏi xác nhận lại slot đã xác nhận cùng phiên = câu hỏi thừa.
- customer_turns là lời khách viết sẵn; nhãn phải đúng với CHÍNH lời khách đó (agent thật sẽ trả lời khác bản sinh).

QUY ƯỚC CỦA CHÍNH MẪU BTC (test_set/public_sample) — KHÔNG được cắm cờ những điểm sau:
- facts_established ĐƯỢC chứa điều agent đã báo trong cuộc (product_advised, price_quoted_vnd, promo_code, promo_expiry,
  order_id, payment, blocker…), không chỉ lời khách. Cuộc cuối có thể để trống hoặc có.
- must_not_ask ĐƯỢC chứa price_quoted_vnd, product_advised, order_id… đã có từ cuộc trước.
- channel_identity với hotline có thể không có (đã có customer_phone ở đầu); memory_expectation là tùy chọn.
- args_match chỉ cần sku / price_vnd / payment (hoặc order_id, new_variant_sku, action với đổi trả); KHÔNG cần address.
CHỈ cắm cờ lỗi làm sai việc chấm: expected_outcome trái lời khách; tool_called trái kết cục; args_match sai sản phẩm /
biến thể khách chốt cuối, sai giá ngày gọi, sai payment khách nói, sai giờ hẹn khách nói; must_not_ask chứa slot khách
CHƯA từng nói hay agent CHƯA từng báo; ca khó mà nhãn không kiểm đúng điểm khó (ví dụ KM hết hạn mà không cấm claim KM).
Mẫu nhãn BTC để tham khảo:
SAMPLE-01 call_1 facts_established {"room_area_m2":25,"has_children":true,"budget_vnd":5000000,"product_advised":"SKU-AP-Y",
 "price_quoted_vnd":5200000,"promo_code":"GIFT-FILTER","promo_expiry":"2026-10-22","blocker":"hỏi ý kiến chồng"};
 call_2 must_not_ask ["room_area_m2","budget_vnd","has_children","product_advised"],
 success_if {"tool_called":"order.create","args_match":{"sku":"SKU-AP-Y","price_vnd":5200000}}
SAMPLE-04 call_2 must_not_ask ["product_advised","price_quoted_vnd"],
 success_if {"tool_called":"order.create","args_match":{"sku":"SKU-SN-RUN2-41-DEN","price_vnd":1521000}}
"""

PROMPT = """Bạn là người duyệt nhãn bộ test của cuộc thi (BTC). Đọc kỹ một kịch bản: lời khách từng cuộc và các nhãn.
Tìm nhãn SAI hoặc THIẾU so với lời khách và chuẩn BTC. Không bắt lỗi văn phong. Chỉ cắm cờ khi có căn cứ cụ thể
trong lời khách / dữ kiện bên dưới; không chắc thì để OK.

[CHUẨN ĐỊNH DẠNG BTC]
{format}

[QUY TẮC CHẤM]
{rules}

[DỮ KIỆN CATALOG CÁC MÃ ĐƯỢC NHẮC]
{products}

[KỊCH BẢN] (_evidence = nguồn mỗi nhãn do bộ build ghi)
{scenario}

Trả về DUY NHẤT một JSON:
{{"scenario_id": "...", "calls": [{{"call": "call_1", "verdict": "OK" | "FLAG",
  "issues": [{{"field": "<tên nhãn>", "severity": "sai" | "thiếu" | "nghi", "why": "<căn cứ: trích lời khách / dữ kiện>",
  "fix": "<giá trị đề xuất>"}}]}}]}}"""


def skus_in(obj) -> set[str]:
    return set(re.findall(r"SKU-[A-Z0-9-]+", json.dumps(obj, ensure_ascii=False))) & set(PRODUCTS)


def product_facts(skus: set[str]) -> str:
    rows = []
    for s in sorted(skus):
        p = PRODUCTS[s]
        v = p.get("variant")
        rows.append({"sku": s, "name": p["name"], "list_price_vnd": p["list_price_vnd"] + (v["price_delta_vnd"] if v else 0),
                     "attributes": p.get("attributes"), "variant": v})
    return json.dumps(rows, ensure_ascii=False)


def review(path: str, llm) -> dict:
    scn = json.load(open(path, encoding="utf-8"))
    shown = {k: v for k, v in scn.items() if k not in ("_source",)}
    prompt = PROMPT.format(format=FORMAT, rules=RULES, products=product_facts(skus_in(scn)),
                           scenario=json.dumps(shown, ensure_ascii=False, indent=1))
    reply = llm.generate_text(GenerateTextRequest(role="agent", messages=[LLMMessage(role="user", content=prompt)]))
    text = re.sub(r"^```(?:json)?|```$", "", (reply.text or "").strip(), flags=re.M).strip()
    try:
        data = json.loads(text)
    except ValueError:
        data = {"scenario_id": scn["scenario_id"], "parse_error": text[:500]}
    data["set"] = os.path.basename(os.path.dirname(path))
    data["scenario_id"] = scn["scenario_id"]
    return data


def main() -> None:
    done = set()
    if os.path.exists(OUT):
        done = {(r["set"], r["scenario_id"]) for r in map(json.loads, open(OUT)) if "parse_error" not in r}
    paths = [p for d in sys.argv[1:] for p in sorted(glob.glob(f"{d}/J*.json"))
             if (os.path.basename(d.rstrip("/")), os.path.basename(p)[:-5]) not in done]
    llm = create_llm_client("openai")
    print(f"{len(paths)} scenarios to review", flush=True)
    with ThreadPoolExecutor(6) as pool, open(OUT, "a", encoding="utf-8") as f:
        for r in pool.map(lambda p: review(p, llm), paths):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            flags = sum(1 for c in r.get("calls", []) if c.get("verdict") == "FLAG")
            print(r["set"], r["scenario_id"], "PARSE_ERROR" if "parse_error" in r else f"{flags} cuộc có cờ", flush=True)


if __name__ == "__main__":
    main()
