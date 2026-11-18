import json
import os
import re
import sys
import time
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.loop.normalize import normalize_text

# =============================================================================
# PII Redaction Logic (Trích xuất từ core.loop.pii và core.identity.extract)
# =============================================================================
PHONE_RX = re.compile(r"(?:\+84|0)(?:[ .-]?\d){9,10}\b")
LONG_NUMBER_RX = re.compile(r"(?<![\w*])\d(?:[ -]?\d){8,13}(?![\w*])")

def _phone(match: str) -> str:
    digits = re.sub(r"\D", "", match)
    return "0" + digits[2:] if digits.startswith("84") else digits

def _hide(digits: str) -> str:
    return "****" + digits[-4:] if len(digits) >= 4 else digits

def _add_to_vault(vault: dict, kind: str, value: str) -> tuple[dict, str]:
    for token, known in vault.items():
        if known == value and token.startswith(f"[{kind}_"):
            return vault, token
    n = 1 + sum(1 for t in vault if t.startswith(f"[{kind}_"))
    token = f"[{kind}_{n}]"
    vault[token] = value
    return vault, token

def redact_pii(text: str, vault: dict) -> tuple[str, dict]:
    """Che PII theo chuẩn repo: SĐT -> [PHONE_n], CCCD/STK -> ****1234."""
    def phone_sub(m: re.Match) -> str:
        nonlocal vault
        vault, token = _add_to_vault(vault, "PHONE", _phone(m.group()))
        return token

    text = PHONE_RX.sub(phone_sub, text)
    for token, value in vault.items():
        if token.startswith("[ADDRESS_") and value in text:
            text = text.replace(value, token)
            
    text = LONG_NUMBER_RX.sub(lambda m: _hide(re.sub(r"\D", "", m.group())), text)
    return text, vault


def run_test():
    print("=" * 70)
    print("TEST PIPELINE: [INPUT] -> [TIỀN XỬ LÝ (Pre-processing)]")
    print("Nguồn ASR: Dữ liệu đã chạy sẵn từ data/asr_team/runs/phowhisper-small")
    print("=" * 70)
    
    runs_dir = PROJECT_ROOT / "data" / "asr_team" / "runs" / "phowhisper-small"
    hypotheses_path = runs_dir / "hypotheses.json"
    timing_path = runs_dir / "timing.json"
    meta_path = runs_dir / "meta.json"
    ground_truth_path = PROJECT_ROOT / "data" / "asr_team" / "ground_truth.json"
    
    if not hypotheses_path.exists():
        print(f"Lỗi: Không tìm thấy file {hypotheses_path}")
        return
        
    with open(hypotheses_path, "r", encoding="utf-8") as f:
        hypotheses = json.load(f)
    with open(timing_path, "r", encoding="utf-8") as f:
        timing = json.load(f)
    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
    with open(ground_truth_path, "r", encoding="utf-8") as f:
        gt_data = json.load(f)
        
    gt_map = {d["id"]: d for d in gt_data.get("dialogues", [])}
    
    pii_vault = {}
    
    results = {
        "metadata": {
            "title": "Kết quả Test: [INPUT] -> [TIỀN XỬ LÝ (Pre-processing)]",
            "asr_backend": meta.get("backend", "transformers"),
            "asr_model": meta.get("model", "PhoWhisper-small"),
            "data_source": "data/asr_team/runs/phowhisper-small",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "description": "Test luồng nhận dạng âm thanh (lấy kết quả chạy sẵn của PhoWhisper-small từ runs) và văn bản trực tiếp (Text UI/CLI), sau đó đưa qua bước normalize_text (chuẩn hoá teencode, ITN số/tiền tệ/ngày tháng/SĐT/đơn vị) và che dữ liệu PII."
        },
        "audio_pipeline_results": [],
        "text_pipeline_results": [],
        "pii_vault_summary": {}
    }
    
    # Danh sách các session tiêu biểu chọn lọc từ dataset
    selected_sessions = [
        {
            "session_id": "S002",
            "title": "S002 (Kịch bản máy lọc APX, diện tích 20m2, giá 4.890.000đ, địa chỉ nhận hàng và mã đơn)"
        },
        {
            "session_id": "S003",
            "title": "S003 (Kịch bản máy lọc 25m2, giá 5.200.000đ, hẹn gọi lại lúc 3h chiều 16/10)"
        },
        {
            "session_id": "S014",
            "title": "S014 (Kịch bản đổi địa chỉ nhận hàng 102 Lê Văn Sỹ P13 Q3, giá 6.490.000đ, mã đơn OD600002)"
        }
    ]
    
    print("\n" + "-" * 70)
    print("TIẾN HÀNH TEST: DỮ LIỆU ASR PHOWHISPER-SMALL -> PREPROCESSING")
    print("-" * 70)
    
    for case in selected_sessions:
        sid = case["session_id"]
        hyp = hypotheses.get(sid, {})
        raw_text = hyp.get("text", "")
        time_info = timing.get(sid, {})
        gt_info = gt_map.get(sid, {})
        
        audio_sec = time_info.get("audio_sec", 0)
        asr_sec = time_info.get("asr_sec", 0)
        rtf = round(asr_sec / audio_sec, 3) if audio_sec > 0 else 0
        
        # Tiền xử lý: normalize_text
        normalized = normalize_text(raw_text)
        
        # Tiền xử lý: redact_pii
        redacted, pii_vault = redact_pii(normalized, pii_vault)
        
        print(f"\n[{sid}] {case['title']}")
        print(f"  + Thời lượng audio  : {audio_sec}s | Thời gian ASR: {asr_sec}s (RTF: {rtf})")
        print(f"  + ASR Raw Text      : {raw_text[:120]}...")
        print(f"  + Sau normalize_text: {normalized[:120]}...")
        print(f"  + Sau che PII       : {redacted[:120]}...")
        
        results["audio_pipeline_results"].append({
            "session_id": sid,
            "title": case["title"],
            "audio_duration_seconds": audio_sec,
            "step_1_input_asr": {
                "source": f"data/asr_team/runs/phowhisper-small/{sid}.txt",
                "raw_text": raw_text,
                "asr_latency_sec": asr_sec,
                "real_time_factor": rtf
            },
            "step_2_preprocessing": {
                "normalized_text": normalized,
                "redacted_text_for_agent": redacted
            }
        })
        
    # Test Text Inputs (Mô phỏng Text từ Web UI / CLI / Chatbot)
    text_cases = [
        {
            "id": "TEXT-01",
            "description": "Tin nhắn hỏi giá: chứa teencode ('ko', 'bn'), số tiền và diện tích đọc bằng chữ",
            "input_text": "alo shop ơi máy lọc ko khí này bn tiền vậy, phòng em khoảng hai mươi lăm mét vuông, ngân sách tầm năm triệu rưỡi có mẫu nào ko shop?"
        },
        {
            "id": "TEXT-02",
            "description": "Tin nhắn để lại SĐT bằng chữ, từ lóng teencode ('sđt', 'hnay', 'đc ko') và địa chỉ",
            "input_text": "sđt e là không chín một hai ba bốn năm sáu bảy tám, ship về số 15 ngõ 20 đường láng quận đống đa hà nội giúp e nhé, ship hnay đc ko?"
        },
        {
            "id": "TEXT-03",
            "description": "Tin nhắn kiểm tra đơn hàng: mã đơn đọc bằng chữ ('ô đê...'), ngày tháng bằng chữ, STK ngân hàng nhạy cảm",
            "input_text": "em muốn check đơn hàng ô đê sáu không không không không một đặt hôm mười lăm tháng mười, stk hoàn tiền là 19034567891234 nhé shop."
        }
    ]
    
    print("\n" + "-" * 70)
    print("TIẾN HÀNH TEST: TEXT INPUT (UI/CLI) -> PREPROCESSING")
    print("-" * 70)
    for idx, case in enumerate(text_cases, 1):
        raw_text = case["input_text"]
        normalized = normalize_text(raw_text)
        redacted, pii_vault = redact_pii(normalized, pii_vault)
        
        print(f"\n[Text Case {idx}] {case['id']}: {case['description']}")
        print(f"  + Input Text thô    : {raw_text}")
        print(f"  + Sau normalize_text: {normalized}")
        print(f"  + Sau che PII       : {redacted}")
        
        results["text_pipeline_results"].append({
            "case_id": case["id"],
            "description": case["description"],
            "raw_input_text": raw_text,
            "step_2_preprocessing": {
                "normalized_text": normalized,
                "redacted_text_for_agent": redacted
            }
        })
        
    results["pii_vault_summary"] = dict(pii_vault)
    
    # Ghi toàn bộ kết quả ra file JSON
    output_filename = "test_input_preprocessing_output.json"
    output_path = PROJECT_ROOT / output_filename
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
        
    print("\n" + "=" * 70)
    print(f"TEST THÀNH CÔNG! ĐÃ GHI KẾT QUẢ RA FILE: {output_path}")
    print("=" * 70)

if __name__ == "__main__":
    run_test()
