"""Add spoken_text to each turn of audio_required sessions: code TN first, then an LLM pass for spoken style.

    PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m simulator.audio.spoken --sessions S011 S004 --env-file ../callcenter-agent-data/.env

Code owns every number and name (core.speech.normalize). The LLM only turns written style into
spoken style and must keep those phrases verbatim. check_turn() rejects bad output; one retry with
the errors, then fall back to the TN text and flag the turn. Every rejection goes to spoken_errors.jsonl.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import time
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

from config.env import load_env_file, optional_env, required_env
from core.speech import TNResult, normalize
from simulator.audio.voices import AGENT_VOICE, customer_voice

DATA_ROOT = Path(__file__).resolve().parents[2] / "data"
DEV_DIR = DATA_ROOT / "dev"
JOURNEY_CSV = DATA_ROOT / "customer_journey_final.csv"
ERROR_LOG = DATA_ROOT / "asr_team" / "spoken_errors.jsonl"

DIALECT_PARTICLES = {
    "bac": "vâng, nhé, thế, ừ, à",
    "nam": "dạ, nha, vậy, á, ừ, nè",
    "trung": "dạ, nghe, nha, ừ, à",
}
# Dialect used to read numbers and units (core.speech knows bac / nam only).
NUMBER_DIALECT = {"bac": "bac", "nam": "nam", "trung": "nam"}


# Written slashes TN leaves alone: "590.000đ/cái" (price per unit), "4L/6.2L" (alternatives).
PER_UNIT_RX = re.compile(r"(\d(?:[\d.,]*\d)?\s?(?:đồng|đ|k))/(?=\s?[^\W\d_])")
ALTERNATIVE_RX = re.compile(r"(\d(?:[\d.,]*\d)?\s?[A-Za-z²]+)/(?=\d)")


# Written forms TN leaves alone (S200, S222, S234, S295): a height "1m65", model alternatives "AirPure X/Y",
# a filter grade "HEPA H13" (H read as its Vietnamese letter name).
HEIGHT_RX = re.compile(r"\b(\d)m(\d{2})\b")
MODEL_ALTERNATIVE_RX = re.compile(r"\b([A-Z][A-Za-z]+) ([A-Z])/([A-Z])\b")
FILTER_GRADE_RX = re.compile(r"\bH(1[0-4])\b")


def unslash(text: str) -> str:
    """Say written forms in words before TN: per-unit prices, unit and model alternatives, heights, filter grades."""
    text = MODEL_ALTERNATIVE_RX.sub(r"\1 \2 hoặc \1 \3", text)
    text = HEIGHT_RX.sub(r"\1 mét \2", FILTER_GRADE_RX.sub(r"hát \1", text))
    return ALTERNATIVE_RX.sub(r"\1 hoặc ", PER_UNIT_RX.sub(r"\1 mỗi ", text))


def spoken_tn(text: str, dialect: str) -> TNResult:
    """TN input for one turn: slashes said in words, numbers read in the speaker's dialect."""
    return normalize(unslash(text), tn_dialect(dialect))


def tn_dialect(dialect: str) -> str:
    """core.speech dialect for a speaker dialect."""
    return NUMBER_DIALECT[dialect]
# Phonetic respellings that break ASR ground truth; allowed only if the source already has them.
RESPELLINGS = {"hông", "hổng", "hong", "dzậy", "dzô", "zậy", "bển", "vầy"}
HONORIFICS = {"anh", "chị", "em", "cô", "chú", "bác", "bạn", "ông", "bà"}
# Words the LLM may drop, add or swap: discourse particles and fillers.
PARTICLES = {"dạ", "vâng", "nha", "nhé", "ạ", "á", "à", "ạ", "vậy", "thế", "nè", "ừ", "ừm", "ờ", "alo", "hen", "ha", "nhỉ", "nghe"}
# Extra words the LLM may add when turning lists or brackets into speech.
CONNECTORS = {"gồm", "là", "và", "với", "thì", "còn", "của", "cho", "loại", "dùng", "để", "nữa", "đến", "tới"}
TEENCODE = {"ko": "không", "k": "không", "hok": "không", "bn": "bao nhiêu", "đc": "được", "dc": "được", "r": "rồi",
            "e": "em", "a": "anh", "c": "chị", "sp": "sản phẩm", "ib": "nhắn", "vs": "với", "j": "gì",
            "ntn": "như thế nào", "thui": "thôi"}
MAX_ADDED_WORDS = 4
BAD_SYMBOLS = set("/()[]{}*#&%_–@<>=+|~^$")

SYSTEM_PROMPT = """Bạn là biên tập viên lời thoại tổng đài tiếng Việt. Việc của bạn: chuyển từng lượt thoại đã chuẩn hoá số sang đúng lời một người Việt NÓI qua điện thoại, để đưa vào máy đọc (TTS). Kết quả vừa là đầu vào TTS vừa là đáp án chuẩn để chấm ASR, nên phải chính xác từng chữ.

LUẬT BẮT BUỘC
1. Giữ nguyên ý và thông tin. Không thêm thông tin, không bỏ thông tin, không thêm câu mới, không trả lời thay nhân vật.
2. Mỗi cụm trong "phai_giu" phải xuất hiện NGUYÊN VĂN trong kết quả (đúng từng chữ, đúng thứ tự chữ trong cụm). Đó là số tiền, số điện thoại, mã đơn, ngày giờ, tên sản phẩm đã được đọc sẵn; tuyệt đối không viết lại, không rút gọn, không đổi "nghìn" ↔ "ngàn", "linh" ↔ "lẻ", "mốt" ↔ "một", "lăm" ↔ "năm", "tư" ↔ "bốn".
3. Không viết chữ số (0-9) dưới bất kỳ dạng nào. Không viết ký hiệu: / ( ) [ ] {{ }} * # & % – _ @.
4. Văn viết → văn nói:
   - "anh/chị", "phường/quận" → chọn đúng một từ theo ngữ cảnh, hoặc nói "phường, quận".
   - Ngoặc đơn: đọc phần trong ngoặc thành một vế tự nhiên ("... , loại dùng cho phòng sáu mươi mét vuông") hoặc bỏ nếu chỉ lặp lại ý.
   - Liệt kê sau dấu hai chấm: nói tự nhiên bằng "gồm", "là", dấu phẩy.
   - Câu quá dài: được tách thành hai câu bằng dấu chấm, nhưng không đổi chữ.
5. Teencode / viết tắt → viết đủ: ko, k, hok → không; bn → bao nhiêu; đc, dc → được; r → rồi; e → em; a → anh; c → chị; sp → sản phẩm; sđt → số điện thoại; ib → nhắn; vs → với; j → gì; ntn → như thế nào; thui → thôi.
6. Vùng miền (cột "mien" của từng lượt): chỉ được dùng các từ đệm sau cho miền đó, và chỉ khi tự nhiên:
   - bac: {bac}
   - nam: {nam}
   - trung: {trung}
   Được đổi từ đệm cuối câu sẵn có sang từ tương ứng của miền (ví dụ lượt miền nam: "nhé" → "nha"). Được thêm TỐI ĐA MỘT từ đệm ngắn mỗi lượt (ví dụ "dạ", "à", "ừm") nếu làm câu tự nhiên hơn.
   - Không TỰ THÊM cách viết theo phát âm địa phương: "hông", "hổng", "dzậy", "dzô", "bển", "vầy".
   - Nhưng nếu câu gốc ĐÃ CÓ những từ đó (ví dụ "rẻ hơn hông em?") thì GIỮ NGUYÊN, không đổi sang "không" hay "nha": "hông" ở cuối câu là từ hỏi, đổi đi là đổi nghĩa câu.
   - Không bỏ tính từ, động từ, danh từ nào của câu gốc (ví dụ "mắc quá" phải giữ "mắc").
   - "ạ" là từ lễ phép của cả hai miền, KHÔNG phải từ miền Bắc: không bao giờ bỏ "ạ". Nhân viên miền nam vẫn nói "rồi ạ", "được ạ". Có thể đứng cùng từ miền: "nha ạ" thì giữ, "nhé ạ" ở lượt miền nam → "nha ạ".
7. Giữ nguyên cách xưng hô của câu gốc (anh, chị, em, cô, chú...). Không thêm người xưng hô mới.
8. Từ mượn tiếng Anh thông dụng được giữ nguyên chữ thường: ok, size, ship, shop, hotline, sale, online, freeship, voucher, combo, inbox, order.
9. Giữ dấu câu (phẩy, chấm, chấm hỏi, chấm than) để máy đọc ngắt nhịp đúng.
10. Lượt đã tự nhiên thì giữ gần như nguyên văn. Thay đổi càng ít càng tốt.
11. Nếu lượt có "loi": bản "ban_truoc_bi_loai" đã bị máy kiểm tra loại vì các lỗi đó. Viết lại từ "cau_da_chuan_hoa_so" và sửa đúng các lỗi đó.

ĐẦU RA: chỉ một đối tượng JSON, không giải thích, không markdown:
{{"turns": [{{"turn_id": "<id>", "spoken_text": "<lời nói>"}}, ...]}}
Đủ mọi turn_id được giao, đúng thứ tự.""".format(**DIALECT_PARTICLES)


def src_hash(text: str) -> str:
    """Short sha1 of the source text, to spot stale spoken_text after a session is regenerated."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def skip_reason(text: str) -> str | None:
    """Turns that must not be voiced: empty text (tool call only) or leaked tool-call JSON."""
    if not text.strip():
        return "empty text (tool call only, nothing said)"
    if "tool_calls" in text or text.lstrip().startswith("{"):
        return "leaked tool_call JSON in agent text"
    return None


def protected_phrases(tn: TNResult) -> list[str]:
    """Spoken forms the LLM must keep, longest first, without duplicates."""
    seen = {s.spoken for s in tn.spans if s.spoken.strip()}
    return sorted(seen, key=len, reverse=True)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def check_turn(source: str, tn: TNResult, out: str, dialect: str) -> list[dict]:
    """Errors in one LLM output turn; empty list means accepted."""
    errors: list[dict] = []
    low, tn_low, src_low = out.lower(), tn.text.lower(), source.lower()
    if not out.strip():
        return [{"type": "empty", "detail": ""}]
    if re.search(r"\d", out):
        errors.append({"type": "digit", "detail": " ".join(re.findall(r"\S*\d\S*", out))})
    if "tool_calls" in low or "{" in out:
        errors.append({"type": "json", "detail": out[:80]})
    for phrase in protected_phrases(tn):
        pat = re.compile(r"(?<!\w)" + re.escape(phrase.lower()) + r"(?!\w)")
        need, got = len(pat.findall(tn_low)), len(pat.findall(low))
        if got < need:
            errors.append({"type": "lost_phrase", "detail": f"{phrase!r} cần {need}, có {got}"})
    symbols = sorted({c for c in out if c in BAD_SYMBOLS})
    if symbols:
        errors.append({"type": "symbol", "detail": "".join(symbols)})
    words, src_words = set(_words(out)), set(_words(source)) | set(_words(tn.text))
    dialect = tn_dialect(dialect)
    wrong_dialect = {"nam": {"nghìn"}, "bac": {"ngàn"}}[dialect] & words - src_words
    if dialect == "nam" and re.search(r"trăm linh\b", low) and "trăm linh" not in tn_low:
        wrong_dialect.add("trăm linh")
    if dialect == "bac" and re.search(r"trăm lẻ\b", low) and "trăm lẻ" not in tn_low:
        wrong_dialect.add("trăm lẻ")
    if wrong_dialect:
        errors.append({"type": "dialect", "detail": ", ".join(sorted(wrong_dialect))})
    respelled = (RESPELLINGS & words) - set(_words(src_low))
    if respelled:
        errors.append({"type": "respelling", "detail": ", ".join(sorted(respelled))})
    new_pronouns = (HONORIFICS & words) - src_words
    if new_pronouns:
        errors.append({"type": "pronoun", "detail": ", ".join(sorted(new_pronouns))})
    foreign = {w for w in re.findall(r"[A-Za-z]+", out) if re.search(r"[fjwzFJWZ]", w)} - set(re.findall(r"[A-Za-z]+", tn.text))
    if foreign:
        errors.append({"type": "latin", "detail": ", ".join(sorted(foreign))})
    ratio = len(out) / max(len(tn.text), 1)
    if abs(len(out) - len(tn.text)) > 20 and not 0.75 <= ratio <= 1.35:
        errors.append({"type": "length", "detail": f"{len(tn.text)} -> {len(out)} ký tự"})
    errors += _word_diff_errors(tn.text, out)
    return errors


def _word_diff_errors(tn_text: str, out: str) -> list[dict]:
    """Content words dropped from, or added to, the TN text. Particles, connectors, slash choices
    ("anh/chị" -> "anh") and teencode expansions are allowed."""
    src, dst = _words(tn_text), _words(out)
    slash_words = {w for pair in re.findall(r"(\w+)/(\w+)", tn_text.lower()) for w in pair}
    may_drop = (PARTICLES - {"ạ"}) | slash_words | set(TEENCODE)  # "ạ" is politeness, never dropped
    may_add = PARTICLES | CONNECTORS | {w for exp in TEENCODE.values() for w in exp.split()}
    dropped, added = [], []
    for op, i1, i2, j1, j2 in SequenceMatcher(a=src, b=dst, autojunk=False).get_opcodes():
        if op in ("delete", "replace"):
            dropped += [w for w in src[i1:i2] if w not in may_drop]
        if op in ("insert", "replace"):
            added += dst[j1:j2]
    errors = []
    # A dropped word that reappears elsewhere was only moved, not lost.
    lost = [w for w in dropped if dst.count(w) < src.count(w)]
    if lost:
        errors.append({"type": "dropped_word", "detail": ", ".join(lost)})
    extra = [w for w in added if w not in may_add and dst.count(w) > src.count(w)]
    if extra or len(added) > MAX_ADDED_WORDS + len(dropped):
        errors.append({"type": "added_word", "detail": ", ".join(extra or added)})
    return errors


class LLM:
    """Chat Completions client for deepseek or openai, with the call params each one accepts."""

    def __init__(self, provider: str, thinking: str, model: str | None = None):
        from openai import OpenAI

        self.provider, self.thinking = provider, thinking
        if provider == "deepseek":
            self.model = model or optional_env("DEEPSEEK_MODEL", "deepseek-v4-flash")
            self.client = OpenAI(api_key=required_env("DEEPSEEK_API_KEY"),
                                 base_url=optional_env("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
        else:
            self.model = model or required_env("OPENAI_MODEL")
            self.client = OpenAI(api_key=required_env("OPENAI_API_KEY"))

    def params(self) -> dict:
        if self.provider == "deepseek":
            return {"max_tokens": 16000, "temperature": 0, "extra_body": {"thinking": {"type": self.thinking}}}
        # GPT-6 models reject any temperature other than the default, so none is sent.
        return {"max_completion_tokens": 16000}


def _ask(llm: LLM, payload: dict) -> tuple[dict[str, str], float]:
    """One LLM call; returns ({turn_id: spoken_text}, seconds)."""
    t0 = time.perf_counter()
    resp = llm.client.chat.completions.create(
        model=llm.model,
        messages=[{"role": "system", "content": SYSTEM_PROMPT},
                  {"role": "user", "content": json.dumps(payload, ensure_ascii=False, indent=1)}],
        **llm.params(),
    )
    raw = resp.choices[0].message.content or ""
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    try:
        data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        turns = {t["turn_id"]: str(t["spoken_text"]) for t in data["turns"]}
    except (ValueError, KeyError, TypeError):
        turns = {}  # every turn counts as missing and goes to the retry
    return turns, time.perf_counter() - t0


def _log_errors(session_id: str, turn: dict, attempt: int, dialect: str, tn: TNResult, out: str, errors: list[dict]) -> None:
    ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
    rec = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "session_id": session_id,
           "turn_id": turn["turn_id"], "speaker": turn["speaker"], "dialect": dialect, "attempt": attempt,
           "errors": errors, "source": turn["text"], "tn_text": tn.text, "output": out}
    with ERROR_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _honorifics() -> dict[str, dict]:
    with JOURNEY_CSV.open(encoding="utf-8-sig", newline="") as f:
        return {r["session_id"]: r for r in csv.DictReader(f)}


def session_path(session_id: str) -> Path:
    return next(DEV_DIR.glob(f"*/{session_id}.json"))


def process_session(llm: LLM, session_id: str, sheet_row: dict) -> dict:
    """Fill spoken_* fields of one session file in place. Returns a small report."""
    path = session_path(session_id)
    session = json.loads(path.read_text(encoding="utf-8"))
    cust = customer_voice(session["customer_id"], session["region"], sheet_row["honorific"])
    session["audio"] = {"agent": AGENT_VOICE, "customer": cust}

    plans: dict[str, tuple[dict, str, TNResult]] = {}
    for turn in session["turns"]:
        dialect = AGENT_VOICE["dialect"] if turn["speaker"] == "A" else cust["dialect"]
        plans[turn["turn_id"]] = (turn, dialect, spoken_tn(turn["text"], dialect))

    todo = [tid for tid, (turn, _, _) in plans.items() if not skip_reason(turn["text"])]
    context = {"khach": f"{sheet_row['honorific']} {sheet_row['customer_name']}", "nhan_vien_xung": "em",
               "kenh": "gọi điện hotline"}
    results: dict[str, tuple[str, str]] = {}
    report = Counter()
    seconds = 0.0
    for attempt in (1, 2):
        if not todo:
            break
        payload = {"ngu_canh": context, "luot": [
            {"turn_id": tid, "nguoi_noi": "nhân viên shop" if plans[tid][0]["speaker"] == "A" else "khách",
             "mien": plans[tid][1], "cau_da_chuan_hoa_so": plans[tid][2].text,
             "phai_giu": protected_phrases(plans[tid][2]),
             **({"ban_truoc_bi_loai": results[tid][0], "loi": results[tid][1]}
                if attempt == 2 and tid in results else {})}
            for tid in todo]}
        outputs, sec = _ask(llm, payload)
        seconds += sec
        failed = []
        for tid in todo:
            turn, dialect, tn = plans[tid]
            out = (outputs.get(tid) or "").strip()
            errors = check_turn(turn["text"], tn, out, dialect) if tid in outputs else [{"type": "missing", "detail": ""}]
            if errors:
                _log_errors(session_id, turn, attempt, dialect, tn, out, errors)
                results[tid] = (out, json.dumps(errors, ensure_ascii=False))
                failed.append(tid)
                report[f"reject_attempt{attempt}"] += 1
            else:
                results[tid] = (out, "ok" if attempt == 1 else "retry_ok")
        todo = failed

    new_turns = []
    for turn in session["turns"]:
        tid = turn["turn_id"]
        _, dialect, tn = plans[tid]
        reason = skip_reason(turn["text"])
        if reason:
            spoken, status = None, "skipped"
        elif tid in todo:
            spoken, status = tn.text, "fallback_tn"
        else:
            spoken, status = results[tid][0], results[tid][1]
        report[status] += 1
        fields = {"spoken_text": spoken, "spoken_dialect": dialect, "spoken_status": status,
                  "spoken_src_sha1": src_hash(turn["text"]),
                  "spoken_entities": [{"kind": s.kind, "source": s.source, "spoken": s.spoken, "value": s.value}
                                      for s in tn.spans if s.kind not in ("number", "range", "lexicon")]}
        if reason:
            fields["spoken_skip_reason"] = reason
        rebuilt = {}
        for k, v in turn.items():
            if k.startswith("spoken_"):
                continue
            rebuilt[k] = v
            if k == "text":
                rebuilt.update(fields)
        new_turns.append(rebuilt)
    session["turns"] = new_turns
    session["audio"]["spoken_by"] = f"{llm.provider}/{llm.model}"
    path.write_text(json.dumps(session, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["llm_seconds"] = round(seconds, 1)
    return dict(report)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sessions", nargs="+", required=True, help="session ids, e.g. S011 S004")
    ap.add_argument("--env-file", default=".env")
    ap.add_argument("--provider", choices=["deepseek", "openai"], default="deepseek")
    ap.add_argument("--model", default=None, help="override DEEPSEEK_MODEL / OPENAI_MODEL from .env")
    ap.add_argument("--thinking", choices=["enabled", "disabled"], default="enabled", help="deepseek only")
    a = ap.parse_args()
    load_env_file(a.env_file)
    sheet = _honorifics()
    llm = LLM(a.provider, a.thinking, a.model)
    for sid in a.sessions:
        print(sid, process_session(llm, sid, sheet[sid]), flush=True)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    main()
